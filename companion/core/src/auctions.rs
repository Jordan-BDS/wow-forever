//! Prix de l'hôtel des ventes : l'addon NaowhForever garde le dernier scan complet dans son `SavedVariables`
//! (`ahPrices`, par hôtel : `prices`, `listed`, `time`). Le compagnon de qui en a le droit sur le site (tout membre)
//! envoie chaque nouveau scan ; chez les autres, rien n'est lu ni envoyé. Notre addon n'y est pour rien.
//!
//! Auctionator est lu de la même façon (`AUCTIONATOR_PRICE_DATABASE`, par royaume : une chaîne CBOR, ou depuis
//! Auctionator 360 une table de chaînes CBOR marquée `serialized`). Sa base ne date pas ses scans à la seconde, seulement au jour : le scan envoyé est le dernier jour
//! où une bonne part de la base a été vue (un scan complet, pas une recherche). Il est daté de l'heure à laquelle
//! Auctionator dit avoir lancé son dernier scan complet (`AUCTIONATOR_SAVEDVARS`, même fichier), si elle tombe
//! dans ce jour, et il part une fois par scan. Sans cette heure, rien ne part (0.7.21 ; avant, il était daté de
//! l'écriture du fichier et repartait dès que les prix de ce jour changeaient). La base compte des quantités,
//! pas des enchères : le nombre d'enchères n'est pas envoyé.

use std::fs;
use std::path::{Path, PathBuf};

use regex::Regex;
use serde::Serialize;

use crate::api::SiteClient;
use crate::config::Config;

/// L'addon tiers dont on lit le scan (fichier `WTF/Account/<compte>/SavedVariables/NaowhForever.lua`).
pub const SCAN_ADDON: &str = "NaowhForever";

/// L'autre addon tiers lu (`SavedVariables/Auctionator.lua`).
pub const AUCTIONATOR: &str = "Auctionator";
/// Jour zéro des jours d'Auctionator : le 1er janvier 2020 (UTC ; l'addon compte en heure locale).
const AUCTIONATOR_DAY_0: i64 = 1_577_836_800;
/// Un jour compte pour un scan complet s'il a vu au moins ce nombre d'objets, et le tiers de la base.
const AUCTIONATOR_MIN_ITEMS: usize = 200;
/// Un scan d'Auctionator part si le fichier a été écrit le jour du scan ou le lendemain. Écrit plus tard, la
/// base est ancienne (0.7.13 : des prix vieux de cinq jours arrivaient dans l'historique du site).
const AUCTIONATOR_FRESH_DAYS: i64 = 2;
/// Où Auctionator note l'heure (horloge du PC) à laquelle il a lancé son dernier scan complet, selon le scan :
/// par pages (le bouton de scan des clients à hôtel des ventes moderne), par copie de tout l'hôtel, ou « tout
/// obtenir » des clients classiques. Lu dans sa version 309.
const AUCTIONATOR_SCAN_TIMES: [&[u8]; 3] = [
    b"[\"TimeOfLastBrowseScan\"] = ",
    b"[\"TimeOfLastReplicateScan\"] = ",
    b"[\"TimeOfLastGetAllScan\"] = ",
];
/// Marge autour du jour d'un scan : Auctionator compte ses jours en heure locale, et le fuseau du joueur n'est
/// pas connu.
const AUCTIONATOR_DAY_SLACK: i64 = 43_200;

/// Le scan d'un hôtel des ventes : par objet, le prix le plus bas à l'unité (cuivre) et le nombre d'enchères.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct HouseScan {
    /// Royaume et faction, tels que l'addon de scan les écrit.
    pub house: String,
    pub scanned_at: i64,
    /// (objet, prix, enchères), trié par objet.
    pub items: Vec<(u32, u64, Option<u32>)>,
}

/// Les fichiers du scan, un par compte WoW de l'installation.
pub fn find_scan_files(game_dir: &Path) -> Vec<PathBuf> {
    find_addon_files(game_dir, SCAN_ADDON)
}

/// Les fichiers `SavedVariables/<addon>.lua`, un par compte WoW de l'installation.
pub fn find_addon_files(game_dir: &Path, addon: &str) -> Vec<PathBuf> {
    let mut found = Vec::new();
    let Ok(entries) = fs::read_dir(crate::wowdir::wtf_accounts_dir(game_dir)) else {
        return found;
    };
    for entry in entries.flatten() {
        let path = entry
            .path()
            .join("SavedVariables")
            .join(format!("{addon}.lua"));
        if path.is_file() {
            found.push(path);
        }
    }
    found.sort();
    found
}

/// Extrait les scans du fichier sans interpréter le reste : le client écrit une entrée par ligne, on suit la
/// profondeur des accolades à partir de `["ahPrices"] = {`, quelle que soit la clé de la table ouverte (texte,
/// nombre, ou aucune) : une table inconnue est traversée sans rien y lire. Un bloc tronqué (fichier en cours
/// d'écriture) ne donne rien.
pub fn extract_scans(lua: &str) -> Vec<HouseScan> {
    let open = Regex::new(r#"^\s*(?:\[(?:"(.+)"|[^\]]+)\] = )?\{\s*$"#).unwrap();
    let close = Regex::new(r"^\s*\},?\s*(?:--.*)?$").unwrap();
    let pair = Regex::new(r"^\s*\[(\d+)\] = (\d+),").unwrap();
    let time = Regex::new(r#"^\s*\["time"\] = (\d+),"#).unwrap();

    struct Building {
        house: String,
        scanned_at: i64,
        prices: std::collections::BTreeMap<u32, u64>,
        listed: std::collections::HashMap<u32, u32>,
    }
    let mut scans = Vec::new();
    let mut depth = 0usize;
    let mut current: Option<Building> = None;
    let mut section = String::new();
    let mut complete = false;
    for line in lua.lines() {
        if depth == 0 {
            if line.trim_start().starts_with(r#"["ahPrices"] = {"#) {
                depth = 1;
            }
            continue;
        }
        if let Some(caps) = open.captures(line) {
            let key = caps.get(1).map(|m| m.as_str());
            if depth == 1 {
                current = key.map(|house| Building {
                    house: house.to_string(),
                    scanned_at: 0,
                    prices: Default::default(),
                    listed: Default::default(),
                });
            } else if depth == 2 {
                section = key.unwrap_or_default().to_string();
            }
            depth += 1;
        } else if close.is_match(line) {
            depth -= 1;
            match depth {
                2 => section.clear(),
                1 => {
                    if let Some(done) = current.take() {
                        if done.scanned_at > 0 && !done.prices.is_empty() {
                            scans.push(HouseScan {
                                house: done.house,
                                scanned_at: done.scanned_at,
                                items: done
                                    .prices
                                    .iter()
                                    .map(|(id, price)| (*id, *price, done.listed.get(id).copied()))
                                    .collect(),
                            });
                        }
                    }
                }
                0 => {
                    complete = true;
                    break;
                }
                _ => {}
            }
        } else if depth == 3 {
            let (Some(caps), Some(building)) = (pair.captures(line), current.as_mut()) else {
                continue;
            };
            let (Ok(id), Ok(value)) = (caps[1].parse::<u32>(), caps[2].parse::<u64>()) else {
                continue;
            };
            match section.as_str() {
                "prices" if value > 0 => {
                    building.prices.insert(id, value);
                }
                "listed" => {
                    building
                        .listed
                        .insert(id, u32::try_from(value).unwrap_or(u32::MAX));
                }
                _ => {}
            }
        } else if depth == 2 {
            if let (Some(caps), Some(building)) = (time.captures(line), current.as_mut()) {
                building.scanned_at = caps[1].parse().unwrap_or(0);
            }
        }
    }
    if complete {
        scans
    } else {
        Vec::new()
    }
}

/// Le dernier scan complet qu'Auctionator garde d'un royaume.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct AuctionatorScan {
    /// Le royaume, tel qu'Auctionator l'écrit.
    pub house: String,
    /// Le jour du scan, compté par Auctionator depuis le 1er janvier 2020.
    pub day: i64,
    /// (objet, prix, rien), trié par objet.
    pub items: Vec<(u32, u64, Option<u32>)>,
}

/// Une valeur CBOR, réduite à ce que la base d'Auctionator contient.
enum Cbor {
    Int(u64),
    Text(Vec<u8>),
    Map(Vec<(Cbor, Cbor)>),
    Other,
}

struct CborReader<'a> {
    data: &'a [u8],
    pos: usize,
}

impl<'a> CborReader<'a> {
    fn take(&mut self, n: usize) -> Option<&'a [u8]> {
        let end = self.pos.checked_add(n)?;
        let slice = self.data.get(self.pos..end)?;
        self.pos = end;
        Some(slice)
    }

    /// (type majeur, information, valeur). Les longueurs indéfinies, que le client n'écrit pas : rien.
    fn head(&mut self) -> Option<(u8, u8, u64)> {
        let first = *self.data.get(self.pos)?;
        self.pos += 1;
        let (major, info) = (first >> 5, first & 31);
        let value = match info {
            0..=23 => u64::from(info),
            24..=27 => {
                let bytes = self.take(1usize << (info - 24))?;
                bytes.iter().fold(0u64, |acc, b| (acc << 8) | u64::from(*b))
            }
            _ => return None,
        };
        Some((major, info, value))
    }

    fn number(value: f64) -> Cbor {
        if value.is_finite() && value >= 0.0 {
            Cbor::Int(value.round() as u64)
        } else {
            Cbor::Other
        }
    }

    fn value(&mut self, depth: usize) -> Option<Cbor> {
        if depth > 16 {
            return None;
        }
        let (major, info, value) = self.head()?;
        Some(match major {
            0 => Cbor::Int(value),
            2 | 3 => Cbor::Text(self.take(usize::try_from(value).ok()?)?.to_vec()),
            4 => {
                // Une liste (la table vide `l`) : lue pour avancer, rien n'en est gardé.
                for _ in 0..value {
                    self.value(depth + 1)?;
                }
                Cbor::Other
            }
            5 => {
                let mut pairs = Vec::new();
                for _ in 0..value {
                    let key = self.value(depth + 1)?;
                    let item = self.value(depth + 1)?;
                    pairs.push((key, item));
                }
                Cbor::Map(pairs)
            }
            6 => self.value(depth + 1)?,
            7 if info == 26 => Self::number(f64::from(f32::from_bits(value as u32))),
            7 if info == 27 => Self::number(f64::from_bits(value)),
            _ => Cbor::Other,
        })
    }
}

/// Le contenu d'une chaîne Lua telle que le client l'écrit : `\\`, `\"`, `\n`, `\r` et `\ddd` (décimal) ; les
/// autres octets sont écrits tels quels.
fn lua_unescape(raw: &[u8]) -> Vec<u8> {
    let mut out = Vec::with_capacity(raw.len());
    let mut i = 0;
    while i < raw.len() {
        let byte = raw[i];
        i += 1;
        if byte != b'\\' || i >= raw.len() {
            out.push(byte);
            continue;
        }
        let escaped = raw[i];
        if escaped.is_ascii_digit() {
            let mut code: u32 = 0;
            let mut digits = 0;
            while digits < 3 && i < raw.len() && raw[i].is_ascii_digit() {
                code = code * 10 + u32::from(raw[i] - b'0');
                i += 1;
                digits += 1;
            }
            out.push((code & 0xff) as u8);
            continue;
        }
        i += 1;
        out.push(match escaped {
            b'n' => b'\n',
            b'r' => b'\r',
            b't' => b'\t',
            b'a' => 7,
            b'b' => 8,
            b'f' => 12,
            b'v' => 11,
            other => other,
        });
    }
    out
}

/// Une clé d'Auctionator lue comme un nombre : l'objet (« 2589 ») ou le jour (« 2507 »), écrits en texte.
fn key_number(key: &Cbor) -> Option<u64> {
    match key {
        Cbor::Int(n) => Some(*n),
        Cbor::Text(text) => std::str::from_utf8(text).ok()?.parse().ok(),
        _ => None,
    }
}

fn field<'c>(pairs: &'c [(Cbor, Cbor)], name: &[u8]) -> Option<&'c Cbor> {
    pairs
        .iter()
        .find(|(key, _)| matches!(key, Cbor::Text(text) if text.as_slice() == name))
        .map(|(_, value)| value)
}

/// Ce qu'on a lu d'un royaume dans `Auctionator.lua` : son dernier scan complet, ou pourquoi il n'y en a pas.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct AuctionatorRealm {
    /// Le royaume, tel qu'Auctionator l'écrit.
    pub house: String,
    pub scan: Option<AuctionatorScan>,
    /// Sans scan : « unreadable » (base d'un autre format, coupée) ou « no_scan » (lisible, pas de scan complet).
    pub kind: &'static str,
    /// Ce qu'on a trouvé, en clair, pour le rapport envoyé au site.
    pub note: String,
}

/// Ce qu'on a lu de `Auctionator.lua`.
#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct AuctionatorFile {
    /// La base de prix (`AUCTIONATOR_PRICE_DATABASE`) est dans le fichier.
    pub found: bool,
    /// Sa version (`__dbversion`), si elle est écrite.
    pub version: Option<i64>,
    /// L'heure à laquelle Auctionator a lancé son dernier scan complet, s'il l'a notée (`AUCTIONATOR_SCAN_TIMES`,
    /// la plus récente). Une seule pour le compte, tous royaumes confondus.
    pub scan_time: Option<i64>,
    pub realms: Vec<AuctionatorRealm>,
}

fn unread(house: String, kind: &'static str, note: String) -> AuctionatorRealm {
    AuctionatorRealm {
        house,
        scan: None,
        kind,
        note,
    }
}

/// La base d'un royaume en cours de lecture, écrite en table Lua : par Auctionator 360, une liste de chaînes CBOR
/// (« parts », 10 000 objets au plus chacune) marquée `serialized = true`.
struct RealmBlock {
    house: String,
    /// Les chaînes de la table, décodées de leur écriture Lua.
    parts: Vec<Vec<u8>>,
    /// Profondeur des tables ouvertes dans celle du royaume.
    depth: usize,
    /// Un objet écrit sous sa clé, en table Lua ou en chaîne : la base n'est pas une liste de parties.
    tables: bool,
    /// Une chaîne de la table coupée.
    cut: bool,
}

/// La valeur d'une ligne `["clé"] = valeur,` ou `[1] = valeur,`, ou la ligne entière pour un élément de liste.
fn line_value(line: &[u8]) -> &[u8] {
    const ASSIGN: &[u8] = b"] = ";
    if line.starts_with(b"[") {
        if let Some(at) = line
            .windows(ASSIGN.len())
            .position(|window| window == ASSIGN)
        {
            return &line[at + ASSIGN.len()..];
        }
    }
    line
}

/// Le contenu d'une chaîne Lua écrite sur une ligne par le client (`"…",`, suivie ou non de `-- [n]`), ou rien si
/// elle est coupée.
fn lua_string(value: &[u8]) -> Option<Vec<u8>> {
    let body = value.strip_prefix(b"\"")?;
    let mut body = body.trim_ascii_end();
    if body.ends_with(b"]") {
        if let Some(at) = body.windows(7).rposition(|window| window == b"\", -- [") {
            body = &body[..=at];
        }
    }
    let body = body.strip_suffix(b",").unwrap_or(body);
    let body = body.strip_suffix(b"\"")?;
    // Un guillemet final échappé (`\"`) n'est pas la fin de la chaîne.
    let escapes = body.iter().rev().take_while(|byte| **byte == b'\\').count();
    (escapes % 2 == 0).then(|| lua_unescape(body))
}

/// Les entrées d'une chaîne CBOR de la base, ou pourquoi elle est illisible. `None` dans `Ok` : la chaîne est le
/// CBOR `null` (Auctionator 360 en écrit une sous la clé `[0]`), sans entrée.
fn cbor_entries(data: &[u8]) -> Result<Option<Vec<(Cbor, Cbor)>>, String> {
    if data == [0xf6] {
        return Ok(None);
    }
    let mut reader = CborReader { data, pos: 0 };
    match reader.value(0) {
        Some(Cbor::Map(entries)) => Ok(Some(entries)),
        _ => Err(format!(
            "chaîne de {} octets illisible (pas du CBOR, premier octet {}) : autre format de base",
            data.len(),
            data.first().copied().unwrap_or(0)
        )),
    }
}

/// Une base de royaume écrite en table Lua, lue jusqu'au bout.
fn realm_from_block(block: RealmBlock) -> AuctionatorRealm {
    let house = block.house;
    if block.tables {
        return unread(
            house,
            "unreadable",
            "base écrite objet par objet, non sérialisée en parties : format d'une autre version d'Auctionator, pas lu"
                .to_string(),
        );
    }
    if block.cut {
        return unread(
            house,
            "unreadable",
            "chaîne de la base coupée (fichier en cours d'écriture ?)".to_string(),
        );
    }
    let mut entries = Vec::new();
    for (index, part) in block.parts.iter().enumerate() {
        match cbor_entries(part) {
            Ok(found) => entries.extend(found.unwrap_or_default()),
            Err(note) => {
                let note = format!("partie {} sur {} : {note}", index + 1, block.parts.len());
                return unread(house, "unreadable", note);
            }
        }
    }
    realm_from_entries(house, &entries)
}

/// Lit `Auctionator.lua` : par royaume, le dernier scan complet ou la raison de son absence. La base d'un
/// royaume est une chaîne CBOR (Auctionator jusqu'à la 309 au moins), ou une table Lua de chaînes CBOR marquée
/// `serialized` (Auctionator 360). Le client écrit ses tables sans indentation : on suit la profondeur des
/// accolades. Par objet, la base garde le dernier prix vu (`m`) et les jours où il a été vu (`h`). Le scan : les
/// objets vus pour la dernière fois le jour le plus récent qui en compte assez (`AUCTIONATOR_MIN_ITEMS` et le tiers
/// de la base) ; des recherches à la main ne font pas un scan.
pub fn read_auctionator(lua: &[u8]) -> AuctionatorFile {
    const KEY_END: &[u8] = b"\"] = ";
    const VERSION: &[u8] = b"__dbversion\"] = ";
    let mut file = AuctionatorFile::default();
    let mut block: Option<RealmBlock> = None;
    for line in lua.split(|byte| *byte == b'\n') {
        let line = line.strip_suffix(b"\r").unwrap_or(line);
        if !file.found {
            // Les variables sont écrites dans l'ordre du .toc : l'état d'Auctionator, avec l'heure de son
            // dernier scan, vient avant la base de prix.
            for key in AUCTIONATOR_SCAN_TIMES.iter() {
                let Some(number) = line.trim_ascii_start().strip_prefix(*key) else {
                    continue;
                };
                let digits: Vec<u8> = number
                    .iter()
                    .copied()
                    .take_while(|byte| byte.is_ascii_digit())
                    .collect();
                let at: Option<i64> = String::from_utf8_lossy(&digits).parse().ok();
                file.scan_time = file.scan_time.max(at.filter(|at| *at > 0));
            }
            file.found = line.starts_with(b"AUCTIONATOR_PRICE_DATABASE = {");
            continue;
        }
        let line = line.trim_ascii_start();
        if let Some(open) = block.as_mut() {
            if line.starts_with(b"}") {
                if open.depth == 0 {
                    file.realms.push(realm_from_block(block.take().unwrap()));
                } else {
                    open.depth -= 1;
                }
                continue;
            }
            let value = line_value(line);
            if open.depth == 0 && line.starts_with(b"[\"") && value.starts_with(b"\"") {
                // Une chaîne sous une clé de texte : un objet sérialisé à lui seul, pas une partie de la base.
                open.tables = true;
            } else if open.depth == 0 && value.starts_with(b"\"") {
                match lua_string(value) {
                    Some(part) => open.parts.push(part),
                    None => open.cut = true,
                }
            } else if value.trim_ascii_end() == b"{" {
                open.depth += 1;
                open.tables = true;
            }
            // Le reste (`["serialized"] = true`, des nombres) ne dit rien des prix.
            continue;
        }
        if line.starts_with(b"}") {
            break;
        }
        // ["royaume"] = "…", ou ["royaume"] = {
        let Some(rest) = line.strip_prefix(b"[\"") else {
            continue;
        };
        if let Some(number) = rest.strip_prefix(VERSION) {
            let digits: Vec<u8> = number
                .iter()
                .copied()
                .take_while(|byte| byte.is_ascii_digit())
                .collect();
            file.version = String::from_utf8_lossy(&digits).parse().ok();
            continue;
        }
        let Some(split) = rest
            .windows(KEY_END.len())
            .position(|window| window == KEY_END)
        else {
            continue;
        };
        let house = String::from_utf8_lossy(&rest[..split]).into_owned();
        let value = &rest[split + KEY_END.len()..];
        if value.trim_ascii_end() == b"{" {
            block = Some(RealmBlock {
                house,
                parts: Vec::new(),
                depth: 0,
                tables: false,
                cut: false,
            });
            continue;
        }
        if !value.starts_with(b"\"") {
            file.realms.push(unread(
                house,
                "unreadable",
                "valeur inattendue à la place de la base de prix".to_string(),
            ));
            continue;
        }
        let Some(data) = lua_string(value) else {
            file.realms.push(unread(
                house,
                "unreadable",
                "ligne de la base coupée (fichier en cours d'écriture ?)".to_string(),
            ));
            continue;
        };
        let realm = match cbor_entries(&data) {
            Ok(entries) => realm_from_entries(house, &entries.unwrap_or_default()),
            Err(note) => unread(house, "unreadable", note),
        };
        file.realms.push(realm);
    }
    // Fichier coupé au milieu d'une base.
    if let Some(open) = block {
        file.realms.push(unread(
            open.house,
            "unreadable",
            "base coupée (fichier en cours d'écriture ?)".to_string(),
        ));
    }
    file
}

/// Le dernier scan complet d'un royaume, d'après les entrées de sa base (objet → `m`, `h`…).
fn realm_from_entries(house: String, entries: &[(Cbor, Cbor)]) -> AuctionatorRealm {
    // (objet, dernier jour vu, dernier prix)
    let mut rows: Vec<(u32, u64, u64)> = Vec::new();
    let mut per_day: std::collections::BTreeMap<u64, usize> = Default::default();
    for (key, value) in entries {
        let Some(id) = key_number(key).and_then(|n| u32::try_from(n).ok()) else {
            continue;
        };
        let Cbor::Map(fields) = value else {
            continue;
        };
        let Some(Cbor::Int(price)) = field(fields, b"m") else {
            continue;
        };
        let Some(Cbor::Map(days)) = field(fields, b"h") else {
            continue;
        };
        let Some(last) = days.iter().filter_map(|(day, _)| key_number(day)).max() else {
            continue;
        };
        if id == 0 || *price == 0 {
            continue;
        }
        rows.push((id, last, *price));
        *per_day.entry(last).or_insert(0) += 1;
    }
    let total = rows.len();
    let Some(day) = per_day
        .iter()
        .rev()
        .find(|(_, count)| **count >= AUCTIONATOR_MIN_ITEMS && **count * 3 >= total)
        .map(|(day, _)| *day)
    else {
        let note = match per_day.iter().max_by_key(|(_, count)| **count) {
            Some((best, count)) => {
                let mut note = format!(
                    "pas de scan complet : {total} objets lisibles sur {} entrées, le jour le plus fourni ({best}) en compte {count} ; il en faut {AUCTIONATOR_MIN_ITEMS} et le tiers de la base",
                    entries.len()
                );
                // Le jour le plus récent, s'il n'est pas le plus fourni : un scan du jour resté trop court
                // se voit ici.
                if let Some((latest, seen)) =
                    per_day.iter().next_back().filter(|(day, _)| *day != best)
                {
                    note.push_str(&format!(
                        " ; le jour le plus récent ({latest}) en compte {seen}"
                    ));
                }
                note
            }
            None => format!(
                "aucun objet lisible sur {} entrées de la base",
                entries.len()
            ),
        };
        return unread(house, "no_scan", note);
    };
    let mut items: Vec<(u32, u64, Option<u32>)> = rows
        .iter()
        .filter(|row| row.1 == day)
        .map(|row| (row.0, row.2, None))
        .collect();
    items.sort();
    let mut note = format!(
        "{} objets vus le dernier jour de scan, sur {total} dans la base",
        items.len()
    );
    // Ce qui a été revu depuis ce jour, sans faire un scan complet : des recherches à la main, ou un scan
    // resté trop court (interrompu). Sans cela, une « base trop ancienne » ne disait pas si le joueur
    // avait tenté un scan depuis.
    let since: usize = per_day.range(day + 1..).map(|(_, count)| *count).sum();
    if let Some((latest, seen)) = per_day.range(day + 1..).next_back() {
        note.push_str(&format!(
            " ; depuis, {since} objets revus, le jour le plus récent ({latest}) en compte {seen}"
        ));
    }
    AuctionatorRealm {
        house: house.clone(),
        scan: Some(AuctionatorScan {
            house,
            day: i64::try_from(day).unwrap_or(0),
            items,
        }),
        kind: "scan",
        note,
    }
}

/// Extrait de `Auctionator.lua` le dernier scan complet de chaque royaume. Une base illisible ou d'un autre
/// format ne donne rien.
pub fn extract_auctionator(lua: &[u8]) -> Vec<AuctionatorScan> {
    read_auctionator(lua)
        .realms
        .into_iter()
        .filter_map(|realm| realm.scan)
        .collect()
}

/// L'empreinte des prix d'un scan (FNV-1a sur chaque objet et son prix), réduite à 53 bits : elle est gardée dans
/// la configuration, que la fenêtre lit en JavaScript.
fn fingerprint(items: &[(u32, u64, Option<u32>)]) -> i64 {
    let mut hash: u64 = 0xcbf2_9ce4_8422_2325;
    for (id, price, _) in items {
        for byte in id.to_le_bytes().iter().chain(price.to_le_bytes().iter()) {
            hash ^= u64::from(*byte);
            hash = hash.wrapping_mul(0x0000_0100_0000_01b3);
        }
    }
    (hash >> 11) as i64
}

/// L'heure du scan complet du jour `day`, si celle qu'Auctionator a notée (`noted`) peut être la sienne : dans ce
/// jour (à `AUCTIONATOR_DAY_SLACK` près) et pas après l'écriture du fichier (`modified`, à une minute près). Elle
/// est notée au lancement du scan : un scan lancé un autre jour ne date pas ces prix.
fn auctionator_scan_time(noted: Option<i64>, day: i64, modified: i64) -> Option<i64> {
    let start = AUCTIONATOR_DAY_0 + day * 86_400;
    noted.filter(|at| {
        *at >= start - AUCTIONATOR_DAY_SLACK
            && *at <= start + 86_400 + AUCTIONATOR_DAY_SLACK
            && *at <= modified + 60
    })
}

/// L'heure de la dernière écriture d'un fichier, en secondes.
fn modified_at(path: &Path) -> Option<i64> {
    let modified = fs::metadata(path).ok()?.modified().ok()?;
    let seconds = modified
        .duration_since(std::time::UNIX_EPOCH)
        .ok()?
        .as_secs();
    i64::try_from(seconds).ok()
}

#[derive(Debug, Clone, Serialize, serde::Deserialize, PartialEq, Eq)]
#[serde(tag = "kind", rename_all = "snake_case")]
pub enum AuctionOutcome {
    /// Le site refuse les prix de ce compte : aucun fichier n'a été lu.
    NotAllowed,
    Unchanged {
        house: String,
    },
    Sent {
        house: String,
        scanned_at: i64,
        items: usize,
    },
    /// Le site avait déjà ce scan (autre PC, compagnon réinstallé).
    Duplicate {
        house: String,
    },
    Failed {
        error: String,
    },
}

/// Envoie un scan et retient qu'il l'a été : `mark` sous `key` dans `config.last_auction_scans`. `label` : le
/// nom montré au joueur. Second retour : la raison donnée par le site quand il n'en veut pas.
fn send(
    client: &SiteClient,
    config: &mut Config,
    scan: &HouseScan,
    key: String,
    mark: i64,
    label: String,
) -> (AuctionOutcome, Option<String>) {
    match client.upload_auctions(scan) {
        Ok(None) => {
            config.last_auction_scans.insert(key, mark);
            let outcome = AuctionOutcome::Sent {
                house: label,
                scanned_at: scan.scanned_at,
                items: scan.items.len(),
            };
            (outcome, None)
        }
        Ok(Some(reason)) => {
            config.last_auction_scans.insert(key, mark);
            (AuctionOutcome::Duplicate { house: label }, Some(reason))
        }
        Err(e) => {
            let outcome = AuctionOutcome::Failed {
                error: format!("{label} : {e}"),
            };
            (outcome, None)
        }
    }
}

/// Ce que le compagnon a fait d'un fichier de scan, dit au site (page Tests, GM) : on y lit pourquoi un scan
/// n'arrive pas sans demander son fichier au joueur.
#[derive(Debug, Clone, Serialize, PartialEq, Eq)]
pub struct ScanReport {
    /// L'addon lu : `SCAN_ADDON` ou `AUCTIONATOR`.
    pub source: String,
    /// L'hôtel ou le royaume, tel que l'addon l'écrit ; vide quand le constat porte sur le fichier.
    pub house: String,
    /// sent, duplicate, unchanged, failed, unreadable, no_scan, stale, no_file, not_allowed.
    pub kind: String,
    pub detail: String,
    /// Le jour du scan, compté par Auctionator.
    pub day: Option<i64>,
    pub items: Option<usize>,
    pub scanned_at: Option<i64>,
    /// L'heure d'écriture du fichier lu.
    pub file_at: Option<i64>,
}

impl ScanReport {
    fn new(source: &str, house: &str, kind: &str, detail: String) -> Self {
        Self {
            source: source.to_string(),
            house: house.to_string(),
            kind: kind.to_string(),
            detail,
            day: None,
            items: None,
            scanned_at: None,
            file_at: None,
        }
    }

    /// Le constat d'un envoi : ce que le site a répondu, avec `note` (ce qu'on avait lu) quand il n'a rien à dire.
    fn of(source: &str, house: &str, outcome: &AuctionOutcome, note: &str) -> Self {
        match outcome {
            AuctionOutcome::Sent {
                scanned_at, items, ..
            } => {
                let mut report = Self::new(source, house, "sent", note.to_string());
                report.scanned_at = Some(*scanned_at);
                report.items = Some(*items);
                report
            }
            AuctionOutcome::Duplicate { .. } => Self::new(
                source,
                house,
                "duplicate",
                "le site a déjà ce scan, ou un autre de cet hôtel à moins de 30 minutes".to_string(),
            ),
            AuctionOutcome::Unchanged { .. } => Self::new(
                source,
                house,
                "unchanged",
                "déjà envoyé : rien de nouveau depuis".to_string(),
            ),
            AuctionOutcome::Failed { error } => Self::new(source, house, "failed", error.clone()),
            AuctionOutcome::NotAllowed => Self::new(
                source,
                house,
                "not_allowed",
                "le site refuse les prix de ce compte".to_string(),
            ),
        }
    }
}

/// Un passage : s'il existe un fichier de scan (NaowhForever ou Auctionator) et que le site autorise ce compte,
/// envoie les scans plus récents que le dernier envoyé. Met à jour `config.last_auction_scans` (à sauvegarder par
/// l'appelant) : l'heure du scan par hôtel pour NaowhForever ; pour Auctionator, le jour du scan sous
/// « Auctionator:<royaume> », l'empreinte de ses prix sous « Auctionator:<royaume>:prix » et, quand Auctionator
/// l'a notée, l'heure du scan sous « Auctionator:<royaume>:heure ». Avec cette heure, un scan part une fois,
/// même si des recherches à la main changent ensuite quelques prix ; sans elle, rien ne part. Ne touche à rien
/// d'autre : un échec ici n'empêche jamais l'envoi des personnages.
pub fn upload_once(
    game_dir: &Path,
    config: &mut Config,
    client: &SiteClient,
) -> Vec<AuctionOutcome> {
    upload_with_reports(game_dir, config, client).0
}

/// `upload_once`, avec en plus un constat par fichier et par royaume (0.7.12), à envoyer au site par l'appelant.
pub fn upload_with_reports(
    game_dir: &Path,
    config: &mut Config,
    client: &SiteClient,
) -> (Vec<AuctionOutcome>, Vec<ScanReport>) {
    let mut outcomes = Vec::new();
    let mut reports = Vec::new();
    if !config.is_paired() {
        return (outcomes, reports);
    }
    let files = find_scan_files(game_dir);
    let auctionator_files = find_addon_files(game_dir, AUCTIONATOR);
    if files.is_empty() && auctionator_files.is_empty() {
        reports.push(ScanReport::new(
            AUCTIONATOR,
            "",
            "no_file",
            "ni Auctionator.lua ni NaowhForever.lua dans les comptes de ce dossier de jeu".to_string(),
        ));
        return (outcomes, reports);
    }
    match client.auction_rights() {
        Ok(true) => {}
        Ok(false) => {
            outcomes.push(AuctionOutcome::NotAllowed);
            return (outcomes, reports);
        }
        // Droit inconnu (site injoignable, jeton révoqué) : on ne dit rien, cette fonction n'existe pas pour qui
        // n'y a pas droit ; l'envoi des personnages signale déjà ces pannes.
        Err(e) => {
            log::warn!("hôtel des ventes : droit d'envoi inconnu ({e})");
            return (outcomes, reports);
        }
    }
    for file in files {
        let text = match fs::read(&file) {
            Ok(bytes) => String::from_utf8_lossy(&bytes).into_owned(),
            Err(e) => {
                let outcome = AuctionOutcome::Failed {
                    error: e.to_string(),
                };
                reports.push(ScanReport::of(SCAN_ADDON, "", &outcome, ""));
                outcomes.push(outcome);
                continue;
            }
        };
        let file_at = modified_at(&file);
        let scans = extract_scans(&text);
        if scans.is_empty() {
            let mut report = ScanReport::new(
                SCAN_ADDON,
                "",
                "no_scan",
                "aucun scan complet dans le fichier".to_string(),
            );
            report.file_at = file_at;
            reports.push(report);
        }
        for scan in scans {
            let house = scan.house.clone();
            let known = config.last_auction_scans.get(&house).copied().unwrap_or(0);
            let (outcome, refusal) = if scan.scanned_at <= known {
                let outcome = AuctionOutcome::Unchanged {
                    house: house.clone(),
                };
                (outcome, None)
            } else {
                let mark = scan.scanned_at;
                send(client, config, &scan, house.clone(), mark, house.clone())
            };
            let mut report = ScanReport::of(SCAN_ADDON, &house, &outcome, "");
            if let Some(reason) = refusal.filter(|reason| !reason.is_empty()) {
                report.detail = reason;
            }
            report.file_at = file_at;
            report.items = Some(scan.items.len());
            report.scanned_at = Some(scan.scanned_at);
            reports.push(report);
            outcomes.push(outcome);
        }
    }
    for file in auctionator_files {
        let bytes = match fs::read(&file) {
            Ok(bytes) => bytes,
            Err(e) => {
                let outcome = AuctionOutcome::Failed {
                    error: e.to_string(),
                };
                reports.push(ScanReport::of(AUCTIONATOR, "", &outcome, ""));
                outcomes.push(outcome);
                continue;
            }
        };
        let Some(modified) = modified_at(&file) else {
            reports.push(ScanReport::new(
                AUCTIONATOR,
                "",
                "failed",
                "date d'écriture du fichier illisible".to_string(),
            ));
            continue;
        };
        let read = read_auctionator(&bytes);
        let noted = read.scan_time;
        let version = match read.version {
            Some(version) => format!(" · base version {version}"),
            None => String::new(),
        };
        if !read.found || read.realms.is_empty() {
            let detail = if read.found {
                "base de prix vide : aucun royaume"
            } else {
                "pas de base de prix (AUCTIONATOR_PRICE_DATABASE) dans le fichier"
            };
            let mut report =
                ScanReport::new(AUCTIONATOR, "", "unreadable", format!("{detail}{version}"));
            report.file_at = Some(modified);
            reports.push(report);
            continue;
        }
        for realm in read.realms {
            let mut note = format!("{}{version}", realm.note);
            let Some(found) = realm.scan else {
                let mut report = ScanReport::new(AUCTIONATOR, &realm.house, realm.kind, note);
                report.file_at = Some(modified);
                reports.push(report);
                continue;
            };
            let label = format!("{} ({AUCTIONATOR})", found.house);
            let key = format!("{AUCTIONATOR}:{}", found.house);
            let print_key = format!("{key}:prix");
            let time_key = format!("{key}:heure");
            let print = fingerprint(&found.items);
            let known = config.last_auction_scans.get(&key).copied().unwrap_or(-1);
            // Le même jour : un nouveau scan si les prix ont changé. Sans empreinte retenue (jour envoyé par une
            // version d'avant), il repart une fois : le site reconnaît le sien s'il l'a déjà.
            let same_prices = config.last_auction_scans.get(&print_key).copied() == Some(print);
            // L'heure notée par Auctionator, si elle peut être celle de ce scan.
            let exact = auctionator_scan_time(noted, found.day, modified);
            if exact.is_some() {
                note.push_str(" · daté du lancement du scan noté par Auctionator");
            }
            let sent_time = config.last_auction_scans.get(&time_key).copied();
            let (day, count) = (found.day, found.items.len());
            // Une base ancienne ne part pas : ses prix dateraient de plusieurs jours.
            if modified > AUCTIONATOR_DAY_0 + (day + AUCTIONATOR_FRESH_DAYS) * 86_400 {
                let mut report = ScanReport::new(
                    AUCTIONATOR,
                    &realm.house,
                    "stale",
                    format!("base trop ancienne : le fichier a été écrit plus d'un jour après son dernier scan complet ({note})"),
                );
                report.day = Some(day);
                report.items = Some(count);
                report.file_at = Some(modified);
                reports.push(report);
                continue;
            }
            // Sans heure de scan, rien ne part (0.7.21) : ces prix ne viennent pas d'un scan complet lancé ce
            // jour-là, ou on ne sait pas quand. Datés de l'écriture du fichier, ils repartaient à chaque
            // déconnexion suivie de quelques recherches, sous une nouvelle date (prod, 25 novembre : des prix de
            // la veille reçus cinq fois, pris pour le dernier scan de l'hôtel).
            let Some(scanned_at) = exact else {
                let mut report = ScanReport::new(
                    AUCTIONATOR,
                    &realm.house,
                    "no_scan",
                    format!("pas d'heure de scan complet notée par Auctionator pour ce jour : rien n'est envoyé, il faut lancer un scan complet depuis Auctionator ({note})"),
                );
                report.day = Some(day);
                report.items = Some(count);
                report.file_at = Some(modified);
                reports.push(report);
                continue;
            };
            // Déjà parti si c'est l'heure du dernier envoi, ou si ce jour et ces prix sont partis avant qu'on la
            // lise (version d'avant) ; on la retient alors sans rien renvoyer.
            let already = if sent_time == Some(scanned_at) {
                true
            } else if sent_time.is_none() && day == known && same_prices {
                config.last_auction_scans.insert(time_key.clone(), scanned_at);
                true
            } else {
                false
            };
            let (outcome, refusal) = if day < known || already {
                (AuctionOutcome::Unchanged { house: label }, None)
            } else {
                let scan = HouseScan {
                    house: found.house,
                    scanned_at,
                    items: found.items,
                };
                let (outcome, refusal) = send(client, config, &scan, key, day, label);
                if matches!(
                    outcome,
                    AuctionOutcome::Sent { .. } | AuctionOutcome::Duplicate { .. }
                ) {
                    config.last_auction_scans.insert(print_key, print);
                    config.last_auction_scans.insert(time_key, scanned_at);
                }
                (outcome, refusal)
            };
            let mut report = ScanReport::of(AUCTIONATOR, &realm.house, &outcome, &note);
            if let Some(reason) = refusal.filter(|reason| !reason.is_empty()) {
                report.detail = reason;
            }
            if !matches!(outcome, AuctionOutcome::Sent { .. }) {
                report.detail = format!("{} ({note})", report.detail);
            }
            report.day = Some(day);
            report.items = Some(count);
            report.scanned_at = Some(scanned_at);
            report.file_at = Some(modified);
            reports.push(report);
            outcomes.push(outcome);
        }
    }
    (outcomes, reports)
}

#[cfg(test)]
mod tests {
    use super::*;
    use httpmock::prelude::*;

    const SAMPLE: &str = r#"
NaowhForeverDB = {
["profiles"] = {
["Default"] = {
["ahPrices"] = true,
["prices"] = {
[1] = 2,
},
},
},
["account"] = {
["ahPrices"] = {
["Forever-Alliance"] = {
["prices"] = {
[15347] = 2000,
[2589] = 100,
[7363] = 600,
},
["requested"] = 1794342462,
["time"] = 1794342484,
["listed"] = {
[15347] = 8,
[2589] = 71,
},
["history"] = {
{
[2589] = 1,
}, -- [1]
[7] = {
["prices"] = {
[2589] = 2,
},
},
},
},
[3] = {
["prices"] = {
[2589] = 3,
},
["time"] = 5,
},
["Forever-Horde"] = {
["requested"] = 1794342000,
},
},
["welcomeSeen"] = true,
},
}
"#;

    fn game_with_scan(tmp: &Path, text: &str) {
        let dir = tmp.join("WTF/Account/WOW1/SavedVariables");
        std::fs::create_dir_all(&dir).unwrap();
        std::fs::write(dir.join("NaowhForever.lua"), text).unwrap();
    }

    #[test]
    fn extracts_each_scanned_house_and_ignores_the_rest_of_the_file() {
        let scans = extract_scans(SAMPLE);
        assert_eq!(
            scans,
            vec![HouseScan {
                house: "Forever-Alliance".into(),
                scanned_at: 1794342484,
                // Triés par objet ; un objet sans compte d'enchères reste envoyé.
                items: vec![
                    (2589, 100, Some(71)),
                    (7363, 600, None),
                    (15347, 2000, Some(8))
                ],
            }]
        );
        assert!(extract_scans("NaowhForeverDB = {\n[\"ahPrices\"] = true,\n}\n").is_empty());
        // Fichier coupé pendant l'écriture : rien, on réessaiera au prochain changement.
        let cut = &SAMPLE[..SAMPLE.find("[\"welcomeSeen\"]").unwrap() - 3];
        assert!(extract_scans(cut).is_empty());
    }

    fn status(server: &MockServer, allowed: bool) -> httpmock::Mock<'_> {
        server.mock(|when, then| {
            when.method(GET)
                .path("/api/sync/auctions/rights/")
                .header("Authorization", "Companion tok");
            then.status(200)
                .json_body(serde_json::json!({ "upload": allowed }));
        })
    }

    fn cbor_text(text: &str) -> Vec<u8> {
        let mut out = vec![0x40 | text.len() as u8];
        out.extend(text.as_bytes());
        out
    }

    fn cbor_uint(n: u16) -> Vec<u8> {
        vec![0x19, (n >> 8) as u8, n as u8]
    }

    fn cbor_map(pairs: &[(Vec<u8>, Vec<u8>)]) -> Vec<u8> {
        let mut out = vec![0xb9, (pairs.len() >> 8) as u8, pairs.len() as u8];
        for (key, value) in pairs {
            out.extend(key);
            out.extend(value);
        }
        out
    }

    /// `Auctionator.lua` avec cette base pour le royaume « PvP », écrite comme le fait le client.
    fn auctionator_file(database: &[u8]) -> Vec<u8> {
        let mut out = b"AUCTIONATOR_CONFIG = {\n}\nAUCTIONATOR_PRICE_DATABASE = {\n[\"__dbversion\"] = 8,\n[\"PvP\"] = \"".to_vec();
        for byte in database {
            match byte {
                b'\\' => out.extend(b"\\\\"),
                b'"' => out.extend(b"\\\""),
                b'\n' => out.extend(b"\\n"),
                b'\r' => out.extend(b"\\r"),
                0 => out.extend(b"\\000"),
                other => out.push(*other),
            }
        }
        out.extend(b"\",\n}\nAUCTIONATOR_POSTING_HISTORY = {\n}\n");
        out
    }

    /// Aujourd'hui, en jours d'Auctionator : le fichier d'un test est écrit maintenant, son scan doit être frais.
    fn today() -> i64 {
        let now = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap()
            .as_secs() as i64;
        (now - AUCTIONATOR_DAY_0) / 86_400
    }

    /// 250 objets : les 240 premiers vus le jour 2507 (le scan complet), les autres le jour 2501 seulement.
    fn auctionator_database(scan_day: &str) -> Vec<u8> {
        auctionator_database_priced(scan_day, 10)
    }

    /// La même base, chaque objet au prix de `factor` fois son numéro.
    fn auctionator_database_priced(scan_day: &str, factor: u16) -> Vec<u8> {
        let mut entries = vec![(cbor_text("version"), vec![0x02])];
        for id in 1..=250u16 {
            let day = if id <= 240 { scan_day } else { "2501" };
            entries.push((
                cbor_text(&id.to_string()),
                cbor_map(&[
                    (cbor_text("a"), cbor_map(&[(cbor_text(day), cbor_uint(3))])),
                    (cbor_text("l"), vec![0x80]),
                    (cbor_text("m"), cbor_uint(id * factor)),
                    (
                        cbor_text("h"),
                        cbor_map(&[
                            (cbor_text("2500"), cbor_uint(1)),
                            (cbor_text(day), cbor_uint(id * factor)),
                        ]),
                    ),
                ]),
            ));
        }
        cbor_map(&entries)
    }

    #[test]
    fn reads_the_last_full_scan_of_auctionator() {
        let scans = extract_auctionator(&auctionator_file(&auctionator_database("2507")));
        assert_eq!(scans.len(), 1);
        assert_eq!(scans[0].house, "PvP");
        assert_eq!(scans[0].day, 2507);
        assert_eq!(scans[0].items.len(), 240);
        assert_eq!(scans[0].items[0], (1, 10, None));
        assert_eq!(scans[0].items[239], (240, 2400, None));
        // Le constat dit ce qui a été revu depuis le jour du scan, quand il y a quelque chose.
        let note = |database: &[u8]| read_auctionator(&auctionator_file(database)).realms[0].note.clone();
        assert_eq!(
            note(&auctionator_database("2507")),
            "240 objets vus le dernier jour de scan, sur 250 dans la base"
        );
        // Jour 2499 : ces 240 objets ont été vus pour la dernière fois le 2500 (le scan), les 10 autres le 2501.
        assert_eq!(
            note(&auctionator_database("2499")),
            "240 objets vus le dernier jour de scan, sur 250 dans la base ; depuis, 10 objets revus, le jour le plus récent (2501) en compte 10"
        );
        // Quelques recherches à la main ne font pas un scan ; une base coupée ou d'un autre format non plus.
        let mut few = vec![(cbor_text("version"), vec![0x02])];
        few.push((
            cbor_text("2589"),
            cbor_map(&[
                (cbor_text("m"), cbor_uint(100)),
                (cbor_text("h"), cbor_map(&[(cbor_text("2507"), cbor_uint(100))])),
            ]),
        ));
        assert!(extract_auctionator(&auctionator_file(&cbor_map(&few))).is_empty());
        let whole = auctionator_database("2507");
        assert!(extract_auctionator(&auctionator_file(&whole[..whole.len() - 4])).is_empty());
        assert!(
            extract_auctionator(b"AUCTIONATOR_PRICE_DATABASE = {\n[\"PvP\"] = {\n},\n}\n")
                .is_empty()
        );
    }

    /// Extrait d'un vrai `Auctionator.lua` écrit par Auctionator 360 sur le client Forever (20 décembre 2026,
    /// scan complet lancé à 1797793107) : 800 entrées de la première chaîne de la base et 700 de la dernière,
    /// gardées octet pour octet, en deux chaînes CBOR ; le reste du fichier tel que le client l'écrit (fins de ligne
    /// CRLF, pas d'indentation, `[0] = null`, `["serialized"] = true`).
    const AUCTIONATOR_360: &[u8] = include_bytes!("../testdata/auctionator_360.lua");

    #[test]
    fn reads_the_parts_written_by_auctionator_360() {
        let read = read_auctionator(AUCTIONATOR_360);
        assert!(read.found);
        assert_eq!(read.version, Some(8));
        assert_eq!(read.scan_time, Some(1797793107));
        // Un seul royaume : « serialized » n'en est pas un.
        assert_eq!(read.realms.len(), 1);
        let realm = &read.realms[0];
        assert_eq!((realm.house.as_str(), realm.kind), ("PvP Alliance", "scan"));
        let scan = realm.scan.as_ref().unwrap();
        // Jour 2545 : le 20 décembre 2026. Les objets à suffixe (« gr:objet:suffixe ») ne sont pas pris.
        assert_eq!(scan.day, 2545);
        assert_eq!(scan.items.len(), 279);
        assert_eq!(scan.items[0], (25, 9899, None));
        assert_eq!(scan.items[278], (287070, 40000, None));
        assert_eq!(
            realm.note,
            "279 objets vus le dernier jour de scan, sur 279 dans la base"
        );
        // L'heure notée tombe dans ce jour : le scan est daté par Auctionator, il peut partir.
        assert_eq!(
            auctionator_scan_time(read.scan_time, scan.day, 1797793208),
            Some(1797793107)
        );
        // Chaque chaîne suivie de son rang en commentaire, comme les clients d'origine écrivent une liste : pareil.
        let mut commented = Vec::new();
        for line in AUCTIONATOR_360.split_inclusive(|byte| *byte == b'\n') {
            match line.strip_suffix(b"\",\r\n") {
                Some(body) if line.starts_with(b"\"") => {
                    commented.extend(body);
                    commented.extend(b"\", -- [1]\r\n");
                }
                _ => commented.extend(line),
            }
        }
        assert_ne!(commented, AUCTIONATOR_360);
        assert_eq!(read_auctionator(&commented), read);
        // Fins de ligne LF : pareil.
        let lf: Vec<u8> = AUCTIONATOR_360
            .iter()
            .copied()
            .filter(|byte| *byte != b'\r')
            .collect();
        assert_eq!(read_auctionator(&lf), read);
        // Indenté d'une tabulation par niveau, comme d'autres clients l'écrivent : pareil.
        let mut indented = Vec::new();
        let mut depth = 0usize;
        for line in lf.split(|byte| *byte == b'\n') {
            if line.starts_with(b"}") {
                depth = depth.saturating_sub(1);
            }
            indented.extend(std::iter::repeat_n(b'\t', depth));
            indented.extend(line);
            indented.push(b'\n');
            if line.ends_with(b"{") {
                depth += 1;
            }
        }
        assert_eq!(read_auctionator(&indented), read);
    }

    #[test]
    fn a_cut_or_unserialized_auctionator_360_base_is_not_read() {
        let marker = b"[\"serialized\"] = true,";
        let at = AUCTIONATOR_360
            .windows(marker.len())
            .position(|window| window == marker)
            .unwrap();
        // Fichier coupé dans la table du royaume.
        let read = read_auctionator(&AUCTIONATOR_360[..at]);
        assert_eq!(read.realms.len(), 1);
        assert_eq!(read.realms[0].kind, "unreadable");
        assert!(read.realms[0].note.contains("base coupée"));
        // Une chaîne coupée au milieu.
        let second = AUCTIONATOR_360
            .windows(4)
            .rposition(|window| window == b"\r\n\"\xb9")
            .unwrap();
        let mut cut = AUCTIONATOR_360[..second + 200].to_vec();
        cut.extend(b"\r\n[\"serialized\"] = true,\r\n},\r\n}\r\n");
        let read = read_auctionator(&cut);
        assert_eq!(read.realms[0].kind, "unreadable");
        assert!(read.realms[0].note.contains("chaîne de la base coupée"));
        // Objets en tables Lua (base non sérialisée) : pas lue, et ses clés ne passent pas pour des royaumes.
        let plain = b"AUCTIONATOR_PRICE_DATABASE = {\r\n[\"__dbversion\"] = 8,\r\n[\"PvP Alliance\"] = {\r\n[\"236\"] = {\r\n[\"m\"] = 5800,\r\n[\"h\"] = {\r\n[\"2545\"] = 5800,\r\n},\r\n},\r\n[\"suffixes\"] = true,\r\n},\r\n}\r\n";
        let read = read_auctionator(plain);
        assert_eq!(read.realms.len(), 1);
        assert_eq!(
            (read.realms[0].house.as_str(), read.realms[0].kind),
            ("PvP Alliance", "unreadable")
        );
        assert!(read.realms[0].note.contains("non sérialisée"));
        // Un objet sérialisé à lui seul sous sa clé (format d'avant les parties) : pas lu non plus, et pas pris
        // pour une partie.
        let keyed = b"AUCTIONATOR_PRICE_DATABASE = {\r\n[\"PvP Alliance\"] = {\r\n[\"236\"] = \"\xa1Am\x19\x16\xa8\",\r\n},\r\n}\r\n";
        let read = read_auctionator(keyed);
        assert_eq!(read.realms.len(), 1);
        assert_eq!(read.realms[0].kind, "unreadable");
        assert!(read.realms[0].note.contains("non sérialisée"));
    }

    #[test]
    fn an_auctionator_scan_without_its_time_is_not_sent() {
        let tmp = tempfile::tempdir().unwrap();
        let dir = tmp.path().join("WTF/Account/WOW1/SavedVariables");
        std::fs::create_dir_all(&dir).unwrap();
        let day = today();
        std::fs::write(
            dir.join("Auctionator.lua"),
            auctionator_file(&auctionator_database(&day.to_string())),
        )
        .unwrap();
        let server = MockServer::start();
        status(&server, true);
        let upload = server.mock(|when, then| {
            when.method(POST).path("/api/sync/auctions/");
            then.status(201).json_body(serde_json::json!({ "id": 1 }));
        });
        let client = SiteClient::new(&server.base_url(), Some("tok".into()));
        let mut config = Config::default();
        config.token = Some("tok".into());
        // Prod, 25 novembre : sans heure de scan, la base partait datée de l'écriture du fichier, puis repartait
        // sous une nouvelle date dès que quelques recherches changeaient ses prix.
        let (outcomes, reports) = upload_with_reports(tmp.path(), &mut config, &client);
        assert!(outcomes.is_empty());
        assert_eq!(upload.hits(), 0);
        assert!(config.last_auction_scans.is_empty());
        assert_eq!(reports.len(), 1);
        assert_eq!(
            (reports[0].source.as_str(), reports[0].house.as_str(), reports[0].kind.as_str()),
            ("Auctionator", "PvP", "no_scan")
        );
        assert_eq!((reports[0].day, reports[0].items), (Some(day), Some(240)));
        assert!(reports[0].detail.contains("pas d'heure de scan"));
        assert!(reports[0].detail.contains("240 objets") && reports[0].detail.contains("base version 8"));
        // D'autres prix, toujours sans heure : rien non plus.
        std::fs::write(
            dir.join("Auctionator.lua"),
            auctionator_file(&auctionator_database_priced(&day.to_string(), 11)),
        )
        .unwrap();
        assert!(upload_once(tmp.path(), &mut config, &client).is_empty());
        assert_eq!(upload.hits(), 0);
    }

    /// `auctionator_file`, avec l'état d'Auctionator écrit avant la base de prix, comme le fait le client.
    fn auctionator_file_scanned(database: &[u8], state: &str) -> Vec<u8> {
        let file = auctionator_file(database);
        let marker = b"AUCTIONATOR_PRICE_DATABASE = {\n";
        let at = file
            .windows(marker.len())
            .position(|window| window == marker)
            .unwrap();
        let mut out = file[..at].to_vec();
        out.extend(format!("AUCTIONATOR_SAVEDVARS = {{\n{state}}}\n").as_bytes());
        out.extend(&file[at..]);
        out
    }

    #[test]
    fn reads_when_auctionator_started_its_last_full_scan() {
        let database = auctionator_database("2507");
        assert_eq!(read_auctionator(&auctionator_file(&database)).scan_time, None);
        let one = auctionator_file_scanned(&database, "[\"TimeOfLastBrowseScan\"] = 1793934725,\n");
        let read = read_auctionator(&one);
        assert_eq!(read.scan_time, Some(1793934725));
        assert_eq!(read.realms.len(), 1);
        // Plusieurs sortes de scan : la plus récente.
        let two = auctionator_file_scanned(
            &database,
            "[\"TimeOfLastReplicateScan\"] = 1793999999,\r\n[\"TimeOfLastBrowseScan\"] = 1793934725,\r\n",
        );
        assert_eq!(read_auctionator(&two).scan_time, Some(1793999999));
        // Dans le jour du scan, à douze heures près, et pas après l'écriture du fichier.
        let start = AUCTIONATOR_DAY_0 + 2507 * 86_400;
        let written = start + 90_000;
        assert_eq!(auctionator_scan_time(Some(start + 3_600), 2507, written), Some(start + 3_600));
        assert_eq!(auctionator_scan_time(Some(start - 3_600), 2507, written), Some(start - 3_600));
        assert_eq!(auctionator_scan_time(Some(start - 86_400), 2507, written), None);
        assert_eq!(auctionator_scan_time(Some(start + 3 * 86_400), 2507, start + 4 * 86_400), None);
        assert_eq!(auctionator_scan_time(Some(written + 3_600), 2507, written), None);
        assert_eq!(auctionator_scan_time(None, 2507, written), None);
    }

    #[test]
    fn an_auctionator_scan_is_dated_when_it_started_and_sent_once() {
        let tmp = tempfile::tempdir().unwrap();
        let dir = tmp.path().join("WTF/Account/WOW1/SavedVariables");
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join("Auctionator.lua");
        let day = today();
        let now = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap()
            .as_secs() as i64;
        let started = now - 7_200;
        let state = |at: i64| format!("[\"TimeOfLastBrowseScan\"] = {at},\n");
        let server = MockServer::start();
        status(&server, true);
        let upload = server.mock(|when, then| {
            when.method(POST).path("/api/sync/auctions/");
            then.status(201).json_body(serde_json::json!({ "id": 1 }));
        });
        let client = SiteClient::new(&server.base_url(), Some("tok".into()));
        let mut config = Config::default();
        config.token = Some("tok".into());
        // Scan lancé il y a deux heures, fichier écrit maintenant : daté d'il y a deux heures.
        let database = auctionator_database(&day.to_string());
        std::fs::write(&path, auctionator_file_scanned(&database, &state(started))).unwrap();
        let (outcomes, reports) = upload_with_reports(tmp.path(), &mut config, &client);
        assert!(matches!(
            &outcomes[0],
            AuctionOutcome::Sent { scanned_at, .. } if *scanned_at == started
        ));
        assert_eq!(reports[0].scanned_at, Some(started));
        assert!(reports[0].detail.contains("lancement du scan"));
        assert_eq!(config.last_auction_scans["Auctionator:PvP:heure"], started);
        // Des recherches à la main changent des prix, sans nouveau scan : rien ne repart.
        let searched = auctionator_database_priced(&day.to_string(), 11);
        std::fs::write(&path, auctionator_file_scanned(&searched, &state(started))).unwrap();
        assert!(matches!(
            &upload_once(tmp.path(), &mut config, &client)[0],
            AuctionOutcome::Unchanged { .. }
        ));
        assert_eq!(upload.hits(), 1);
        // Un nouveau scan le même jour : il part, à sa propre heure.
        let again = now - 600;
        std::fs::write(&path, auctionator_file_scanned(&searched, &state(again))).unwrap();
        assert!(matches!(
            &upload_once(tmp.path(), &mut config, &client)[0],
            AuctionOutcome::Sent { scanned_at, .. } if *scanned_at == again
        ));
        assert_eq!(upload.hits(), 2);
        assert_eq!(config.last_auction_scans["Auctionator:PvP:heure"], again);
        // Une heure d'un autre jour ne date pas ces prix : rien ne part, le dernier envoi reste retenu.
        let other = auctionator_database_priced(&day.to_string(), 12);
        std::fs::write(&path, auctionator_file_scanned(&other, &state(now - 4 * 86_400))).unwrap();
        let (outcomes, reports) = upload_with_reports(tmp.path(), &mut config, &client);
        assert!(outcomes.is_empty());
        assert_eq!(reports[0].kind, "no_scan");
        assert!(reports[0].detail.contains("pas d'heure de scan"));
        assert_eq!(upload.hits(), 2);
        assert_eq!(config.last_auction_scans["Auctionator:PvP:heure"], again);
    }

    #[test]
    fn a_scan_sent_before_its_time_was_read_is_not_sent_again() {
        let tmp = tempfile::tempdir().unwrap();
        let dir = tmp.path().join("WTF/Account/WOW1/SavedVariables");
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join("Auctionator.lua");
        let day = today();
        let server = MockServer::start();
        status(&server, true);
        let upload = server.mock(|when, then| {
            when.method(POST).path("/api/sync/auctions/");
            then.status(201).json_body(serde_json::json!({ "id": 1 }));
        });
        let client = SiteClient::new(&server.base_url(), Some("tok".into()));
        let mut config = Config::default();
        config.token = Some("tok".into());
        // Envoyé par une version d'avant la 0.7.15 : le jour et l'empreinte des prix retenus, pas l'heure.
        let database = auctionator_database(&day.to_string());
        let sent = extract_auctionator(&auctionator_file(&database));
        config.last_auction_scans.insert("Auctionator:PvP".into(), day);
        config
            .last_auction_scans
            .insert("Auctionator:PvP:prix".into(), fingerprint(&sent[0].items));
        // La version qui lit l'heure : mêmes prix, même jour, le scan ne repart pas mais son heure est retenue.
        let started = AUCTIONATOR_DAY_0 + day * 86_400 + 60;
        let state = format!("[\"TimeOfLastBrowseScan\"] = {started},\n");
        std::fs::write(&path, auctionator_file_scanned(&database, &state)).unwrap();
        assert!(matches!(
            &upload_once(tmp.path(), &mut config, &client)[0],
            AuctionOutcome::Unchanged { .. }
        ));
        assert_eq!(upload.hits(), 0);
        assert_eq!(config.last_auction_scans["Auctionator:PvP:heure"], started);
    }

    #[test]
    fn an_old_auctionator_base_is_not_sent() {
        let tmp = tempfile::tempdir().unwrap();
        let dir = tmp.path().join("WTF/Account/WOW1/SavedVariables");
        std::fs::create_dir_all(&dir).unwrap();
        // Dernier scan complet il y a cinq jours, fichier écrit maintenant.
        let old = today() - 5;
        std::fs::write(
            dir.join("Auctionator.lua"),
            auctionator_file(&auctionator_database(&old.to_string())),
        )
        .unwrap();
        let server = MockServer::start();
        status(&server, true);
        let upload = server.mock(|when, then| {
            when.method(POST).path("/api/sync/auctions/");
            then.status(201).json_body(serde_json::json!({ "id": 1 }));
        });
        let client = SiteClient::new(&server.base_url(), Some("tok".into()));
        let mut config = Config::default();
        config.token = Some("tok".into());
        let (outcomes, reports) = upload_with_reports(tmp.path(), &mut config, &client);
        assert!(outcomes.is_empty());
        assert_eq!(upload.hits(), 0);
        assert_eq!(reports[0].kind, "stale");
        assert_eq!((reports[0].day, reports[0].items), (Some(old), Some(240)));
        assert!(config.last_auction_scans.is_empty());
        // Le scan de la veille part encore.
        let eve = today() - 1;
        let state = format!(
            "[\"TimeOfLastBrowseScan\"] = {},
",
            AUCTIONATOR_DAY_0 + eve * 86_400 + 3_600
        );
        std::fs::write(
            dir.join("Auctionator.lua"),
            auctionator_file_scanned(&auctionator_database(&eve.to_string()), &state),
        )
        .unwrap();
        let (outcomes, _) = upload_with_reports(tmp.path(), &mut config, &client);
        assert!(matches!(&outcomes[0], AuctionOutcome::Sent { .. }));
    }

    #[test]
    fn the_site_says_why_it_refuses_a_scan() {
        let tmp = tempfile::tempdir().unwrap();
        game_with_scan(tmp.path(), SAMPLE);
        let server = MockServer::start();
        status(&server, true);
        server.mock(|when, then| {
            when.method(POST).path("/api/sync/auctions/");
            then.status(409)
                .json_body(serde_json::json!({ "detail": "Scan partiel : 3 objets." }));
        });
        let client = SiteClient::new(&server.base_url(), Some("tok".into()));
        let mut config = Config::default();
        config.token = Some("tok".into());
        let (outcomes, reports) = upload_with_reports(tmp.path(), &mut config, &client);
        assert!(matches!(&outcomes[0], AuctionOutcome::Duplicate { .. }));
        assert_eq!(reports[0].kind, "duplicate");
        assert_eq!(reports[0].detail, "Scan partiel : 3 objets.");
        // Retenu : il ne repart pas.
        assert_eq!(config.last_auction_scans["Forever-Alliance"], 1794342484);
    }

    #[test]
    fn reports_say_why_no_scan_left() {
        let tmp = tempfile::tempdir().unwrap();
        let dir = tmp.path().join("WTF/Account/WOW1/SavedVariables");
        std::fs::create_dir_all(&dir).unwrap();
        let server = MockServer::start();
        status(&server, true);
        let client = SiteClient::new(&server.base_url(), Some("tok".into()));
        let mut config = Config::default();
        config.token = Some("tok".into());
        // Aucun fichier de scan : un constat, sans rien demander au site.
        let (outcomes, reports) = upload_with_reports(tmp.path(), &mut config, &client);
        assert!(outcomes.is_empty());
        assert_eq!(reports[0].kind, "no_file");
        // Une base en table Lua (autre version d'Auctionator) et une base sans scan complet.
        let mut few = vec![(cbor_text("version"), vec![0x02])];
        few.push((
            cbor_text("2589"),
            cbor_map(&[
                (cbor_text("m"), cbor_uint(100)),
                (
                    cbor_text("h"),
                    cbor_map(&[(cbor_text("2507"), cbor_uint(100))]),
                ),
            ]),
        ));
        let mut file = auctionator_file(&cbor_map(&few));
        let marker = b"AUCTIONATOR_PRICE_DATABASE = {\n";
        let at = file
            .windows(marker.len())
            .position(|window| window == marker)
            .unwrap()
            + marker.len();
        drop(
            file.splice(
                at..at,
                b"[\"PvE\"] = {\n[\"2589\"] = {\n[\"m\"] = 100,\n},\n},\n"
                    .iter()
                    .copied(),
            ),
        );
        std::fs::write(dir.join("Auctionator.lua"), &file).unwrap();
        let (outcomes, reports) = upload_with_reports(tmp.path(), &mut config, &client);
        assert!(outcomes.is_empty());
        assert_eq!(reports.len(), 2);
        assert_eq!(
            (reports[0].house.as_str(), reports[0].kind.as_str()),
            ("PvE", "unreadable")
        );
        assert!(reports[0].detail.contains("non sérialisée"));
        assert_eq!(
            (reports[1].house.as_str(), reports[1].kind.as_str()),
            ("PvP", "no_scan")
        );
        assert!(reports[1]
            .detail
            .contains("pas de scan complet : 1 objets lisibles"));
        assert!(config.last_auction_scans.is_empty());
    }

    #[test]
    fn unknown_rights_stay_silent() {
        let tmp = tempfile::tempdir().unwrap();
        game_with_scan(tmp.path(), SAMPLE);
        let mut config = Config::default();
        config.token = Some("tok".into());
        // Site injoignable : rien à afficher, rien d'envoyé.
        let down = SiteClient::new("http://127.0.0.1:9", Some("tok".into()));
        assert!(upload_once(tmp.path(), &mut config, &down).is_empty());
        // Site plus ancien, sans cette fonction : pas de droit.
        let server = MockServer::start();
        server.mock(|when, then| {
            when.method(GET).path("/api/sync/auctions/rights/");
            then.status(404);
        });
        let old = SiteClient::new(&server.base_url(), Some("tok".into()));
        assert_eq!(
            upload_once(tmp.path(), &mut config, &old),
            vec![AuctionOutcome::NotAllowed]
        );
    }

    #[test]
    fn sends_a_new_scan_once_when_the_site_allows_it() {
        let tmp = tempfile::tempdir().unwrap();
        game_with_scan(tmp.path(), SAMPLE);
        let server = MockServer::start();
        status(&server, true);
        let upload = server.mock(|when, then| {
            when.method(POST)
                .path("/api/sync/auctions/")
                .header("Authorization", "Companion tok")
                .json_body(serde_json::json!({
                    "house": "Forever-Alliance", "scanned_at": 1794342484,
                    "items": [[2589, 100, 71], [7363, 600, null], [15347, 2000, 8]],
                    "timed": true
                }));
            then.status(201).json_body(serde_json::json!({ "id": 1 }));
        });
        let client = SiteClient::new(&server.base_url(), Some("tok".into()));
        let mut config = Config::default();
        assert!(upload_once(tmp.path(), &mut config, &client).is_empty()); // pas appairé
        config.token = Some("tok".into());
        assert_eq!(
            upload_once(tmp.path(), &mut config, &client),
            vec![AuctionOutcome::Sent {
                house: "Forever-Alliance".into(),
                scanned_at: 1794342484,
                items: 3
            }]
        );
        assert_eq!(
            upload_once(tmp.path(), &mut config, &client),
            vec![AuctionOutcome::Unchanged {
                house: "Forever-Alliance".into()
            }]
        );
        assert_eq!(upload.hits(), 1);
    }

    #[test]
    fn members_never_read_nor_send_anything() {
        let tmp = tempfile::tempdir().unwrap();
        game_with_scan(tmp.path(), SAMPLE);
        let server = MockServer::start();
        status(&server, false);
        let upload = server.mock(|when, then| {
            when.method(POST).path("/api/sync/auctions/");
            then.status(403);
        });
        let client = SiteClient::new(&server.base_url(), Some("tok".into()));
        let mut config = Config::default();
        config.token = Some("tok".into());
        assert_eq!(
            upload_once(tmp.path(), &mut config, &client),
            vec![AuctionOutcome::NotAllowed]
        );
        assert_eq!(upload.hits(), 0);
        assert!(config.last_auction_scans.is_empty());
    }

    #[test]
    fn no_scan_addon_means_no_call_to_the_site_at_all() {
        let tmp = tempfile::tempdir().unwrap();
        std::fs::create_dir_all(tmp.path().join("WTF/Account/WOW1/SavedVariables")).unwrap();
        let server = MockServer::start();
        let me = status(&server, true);
        let client = SiteClient::new(&server.base_url(), Some("tok".into()));
        let mut config = Config::default();
        config.token = Some("tok".into());
        assert!(upload_once(tmp.path(), &mut config, &client).is_empty());
        assert_eq!(me.hits(), 0);
    }

    #[test]
    fn already_known_scan_is_remembered_and_site_errors_are_retried() {
        let tmp = tempfile::tempdir().unwrap();
        game_with_scan(tmp.path(), SAMPLE);
        let server = MockServer::start();
        status(&server, true);
        let mut refused = server.mock(|when, then| {
            when.method(POST).path("/api/sync/auctions/");
            then.status(500);
        });
        let client = SiteClient::new(&server.base_url(), Some("tok".into()));
        let mut config = Config::default();
        config.token = Some("tok".into());
        assert!(matches!(
            upload_once(tmp.path(), &mut config, &client)[0],
            AuctionOutcome::Failed { .. }
        ));
        assert!(config.last_auction_scans.is_empty()); // on réessaiera
        refused.delete();
        server.mock(|when, then| {
            when.method(POST).path("/api/sync/auctions/");
            then.status(409)
                .json_body(serde_json::json!({ "detail": "Ce scan a déjà été reçu." }));
        });
        assert_eq!(
            upload_once(tmp.path(), &mut config, &client),
            vec![AuctionOutcome::Duplicate {
                house: "Forever-Alliance".into()
            }]
        );
        assert_eq!(config.last_auction_scans["Forever-Alliance"], 1794342484);
    }
}
