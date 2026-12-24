//! Le site : appairage (code → jeton), import d'un code d'export, état du compagnon.

use serde::{Deserialize, Serialize};

use crate::error::{CoreError, Result};

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct Device {
    pub id: i64,
    pub name: String,
}

#[derive(Debug, Clone, Deserialize)]
pub struct PairResponse {
    pub token: String,
    pub device: Device,
    pub display_name: String,
}

#[derive(Debug, Clone, Deserialize, Default, PartialEq, Eq)]
pub struct Summary {
    #[serde(default)]
    pub applied: u32,
    #[serde(default)]
    pub created: u32,
    #[serde(default)]
    pub pending: u32,
    #[serde(default)]
    pub ignored: u32,
    #[serde(default)]
    pub stale: u32,
    #[serde(default)]
    pub refused: u32,
    #[serde(default)]
    pub new_recipes: u32,
    #[serde(default)]
    pub craft_actions: u32,
    #[serde(default)]
    pub craft_errors: u32,
}

impl Summary {
    /// « 2 mis à jour, 1 créé, 12 nouvelles recettes »
    pub fn describe(&self) -> String {
        let mut parts = Vec::new();
        let plural = |n: u32, one: &str, many: &str| {
            if n > 1 {
                format!("{n} {many}")
            } else {
                format!("{n} {one}")
            }
        };
        if self.applied > 0 {
            parts.push(format!("{} mis à jour", self.applied));
        }
        if self.created > 0 {
            parts.push(plural(self.created, "créé", "créés"));
        }
        if self.pending > 0 {
            parts.push(format!("{} à rattacher", self.pending));
        }
        if self.ignored > 0 {
            parts.push(plural(self.ignored, "ignoré", "ignorés"));
        }
        if self.stale > 0 {
            parts.push(format!("{} déjà à jour", self.stale));
        }
        if self.refused > 0 {
            parts.push(plural(self.refused, "refusé", "refusés"));
        }
        if self.new_recipes > 0 {
            parts.push(plural(
                self.new_recipes,
                "nouvelle recette",
                "nouvelles recettes",
            ));
        }
        if self.craft_actions > 0 {
            parts.push(plural(
                self.craft_actions,
                "action de craft validée",
                "actions de craft validées",
            ));
        }
        if self.craft_errors > 0 {
            parts.push(plural(
                self.craft_errors,
                "action de craft refusée",
                "actions de craft refusées",
            ));
        }
        if parts.is_empty() {
            "rien de nouveau".to_string()
        } else {
            parts.join(", ")
        }
    }
}

#[derive(Debug, Clone, Deserialize)]
pub struct Snapshot {
    pub full_name: String,
    pub status: String,
    #[serde(default)]
    pub note: String,
}

#[derive(Debug, Clone, Deserialize)]
pub struct ImportBatch {
    pub id: i64,
    pub received_at: String,
    #[serde(default)]
    pub summary: Summary,
    #[serde(default)]
    pub snapshots: Vec<Snapshot>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct CompanionStatus {
    pub display_name: String,
    pub device: Device,
    pub last_import: Option<ImportBatch>,
}

/// Un personnage tel que le site le fusionne (toutes installations), à recopier dans l'addon.
#[derive(Debug, Clone, Deserialize, PartialEq)]
pub struct StateCharacter {
    pub guid: String,
    #[serde(default)]
    pub name: Option<String>,
    #[serde(default)]
    pub surname: Option<String>,
    #[serde(default)]
    pub realm: Option<String>,
    #[serde(default)]
    pub class: Option<String>,
    #[serde(default)]
    pub race: Option<String>,
    #[serde(default)]
    pub level: Option<i64>,
    #[serde(default)]
    pub counting_since: Option<i64>,
    #[serde(default)]
    pub counters: serde_json::Value,
    #[serde(default)]
    pub journal: serde_json::Value,
    #[serde(default)]
    pub events: serde_json::Value,
    #[serde(default)]
    pub mobs: serde_json::Value,
    #[serde(default)]
    pub pvp: serde_json::Value,
    #[serde(default)]
    pub played: Option<i64>,
    #[serde(default)]
    pub previous_guids: serde_json::Value,
    /// Installation → horodatage du dernier export qu'elle a fourni au site : ce que cet état contient.
    #[serde(default)]
    pub bases: std::collections::BTreeMap<String, i64>,
}

/// Une tête mise à prix du tableau Wanted de la guilde, à recopier dans `db.wanted` de l'addon.
#[derive(Debug, Clone, Deserialize, PartialEq)]
pub struct StateWanted {
    pub name: String,
    #[serde(default)]
    pub class: Option<String>,
    #[serde(default)]
    pub points: i64,
    #[serde(default)]
    pub kills: i64,
    /// Heure du dernier kill par la guilde : la prime a été encaissée à ce moment-là, `points` compte depuis.
    #[serde(default)]
    pub cashed: Option<i64>,
    #[serde(default)]
    pub last_t: Option<i64>,
    #[serde(default)]
    pub map: Option<i64>,
    #[serde(default)]
    pub x: Option<f64>,
    #[serde(default)]
    pub y: Option<f64>,
}

/// Une prime posée à la main (sur le site, ou en jeu par `/mf prime`), à recopier dans `db.bounties` de l'addon.
#[derive(Debug, Clone, Deserialize, PartialEq)]
pub struct StateBounty {
    /// Identifiant de la prime : celui de l'addon si elle a été posée en jeu, « s » et son numéro sinon.
    pub id: String,
    pub name: String,
    /// Pièces d'or par kill.
    #[serde(default)]
    pub gold: i64,
    /// Objets offerts par kill, en clair (« 2 × Lotus noir »).
    #[serde(default)]
    pub item: Option<String>,
    /// Mot du commanditaire. Les anciens serveurs ne le transmettent pas.
    #[serde(default)]
    pub note: Option<String>,
    /// Appartenance au compte associé au compagnon, indépendante du nom du personnage.
    #[serde(default)]
    pub mine: Option<bool>,
    /// Kills payés au plus.
    #[serde(default)]
    pub max: i64,
    #[serde(default)]
    pub t: i64,
    /// Nom du commanditaire sur le site.
    #[serde(default)]
    pub by: Option<String>,
    /// Kills comptés par le site.
    #[serde(default)]
    pub kills: i64,
    /// Finie ou annulée : l'addon cesse d'alerter.
    #[serde(default)]
    pub closed: bool,
    /// « g » : prime de guilde, `name` est le nom de la guilde visée.
    #[serde(default)]
    pub kind: Option<String>,
}

#[derive(Debug, Clone, Deserialize, PartialEq)]
pub struct SiteState {
    pub seed_at: i64,
    #[serde(default)]
    pub characters: Vec<StateCharacter>,
    #[serde(default)]
    pub wanted: Vec<StateWanted>,
    #[serde(default)]
    pub bounties: Vec<StateBounty>,
    /// Catalogue, commandes et accusés. Absent sur les anciennes versions du site.
    #[serde(default)]
    pub workshop: Option<serde_json::Value>,
}

#[derive(Debug, Deserialize)]
struct ErrorBody {
    #[serde(default)]
    detail: Option<String>,
    #[serde(default)]
    code: Option<serde_json::Value>,
}

pub struct SiteClient {
    base_url: String,
    token: Option<String>,
    http: reqwest::blocking::Client,
}

impl SiteClient {
    pub fn new(base_url: &str, token: Option<String>) -> Self {
        let http = reqwest::blocking::Client::builder()
            .user_agent(format!(
                "WoWForeverGuilde-Companion/{}",
                env!("CARGO_PKG_VERSION")
            ))
            .timeout(std::time::Duration::from_secs(30))
            .build()
            .expect("client HTTP");
        Self {
            base_url: base_url.trim_end_matches('/').to_string(),
            token,
            http,
        }
    }

    pub fn set_token(&mut self, token: Option<String>) {
        self.token = token;
    }

    fn url(&self, path: &str) -> String {
        format!(
            "{}/api/sync/{}",
            self.base_url,
            path.trim_start_matches('/')
        )
    }

    fn authed(&self, req: reqwest::blocking::RequestBuilder) -> reqwest::blocking::RequestBuilder {
        match &self.token {
            Some(token) => req.header("Authorization", format!("Companion {token}")),
            None => req,
        }
    }

    fn error_from(response: reqwest::blocking::Response) -> CoreError {
        let status = response.status().as_u16();
        let message = response
            .json::<ErrorBody>()
            .ok()
            .and_then(|b| {
                b.detail.or_else(|| {
                    b.code.map(|c| match c {
                        serde_json::Value::Array(items) => items
                            .iter()
                            .filter_map(|i| i.as_str())
                            .collect::<Vec<_>>()
                            .join(" "),
                        other => other.to_string(),
                    })
                })
            })
            .unwrap_or_else(|| match status {
                401 => "jeton inconnu ou révoqué : refais l'appairage".to_string(),
                _ => format!("le site a répondu {status}"),
            });
        CoreError::Api { status, message }
    }

    /// Échange le code d'appairage affiché sur le site contre un jeton longue durée.
    pub fn pair(&self, code: &str, device_name: &str) -> Result<PairResponse> {
        let response = self
            .http
            .post(self.url("pair/"))
            .json(&serde_json::json!({ "code": code.trim(), "device_name": device_name }))
            .send()?;
        if response.status().is_success() {
            Ok(response.json()?)
        } else {
            Err(Self::error_from(response))
        }
    }

    /// Envoie un code d'export tel quel. `Err(Duplicate)` si le site l'a déjà reçu.
    pub fn import(&self, code: &str) -> Result<ImportBatch> {
        let response = self
            .authed(self.http.post(self.url("import/")))
            .json(&serde_json::json!({ "code": code }))
            .send()?;
        match response.status().as_u16() {
            200 | 201 => Ok(response.json()?),
            409 => Err(CoreError::Duplicate),
            _ => Err(Self::error_from(response)),
        }
    }

    pub fn status(&self) -> Result<CompanionStatus> {
        let response = self
            .authed(self.http.get(self.url("companion/me/")))
            .send()?;
        if response.status().is_success() {
            Ok(response.json()?)
        } else {
            Err(Self::error_from(response))
        }
    }

    /// Ce compte peut-il envoyer les scans de l'hôtel des ventes ? Un site plus ancien (404) : non.
    pub fn auction_rights(&self) -> Result<bool> {
        #[derive(Deserialize)]
        struct Rights {
            #[serde(default)]
            upload: bool,
        }
        let response = self
            .authed(self.http.get(self.url("auctions/rights/")))
            .send()?;
        match response.status().as_u16() {
            200 => Ok(response.json::<Rights>()?.upload),
            404 => Ok(false),
            _ => Err(Self::error_from(response)),
        }
    }

    /// Envoie un scan complet de l'hôtel des ventes. `Ok(None)` : enregistré ; `Ok(Some(raison))` : le site n'en
    /// veut pas et le dit (déjà reçu, trop proche d'un autre, partiel), inutile de le renvoyer. `timed` : la date
    /// est l'heure du scan notée par l'addon de scan, jamais celle de l'écriture du fichier (le site refuse sans
    /// cela un scan sans nombre d'enchères, celui d'Auctionator).
    pub fn upload_auctions(&self, scan: &crate::auctions::HouseScan) -> Result<Option<String>> {
        let response = self
            .authed(self.http.post(self.url("auctions/")))
            .json(&serde_json::json!({
                "house": scan.house,
                "scanned_at": scan.scanned_at,
                "items": scan.items,
                "timed": true,
            }))
            .send()?;
        match response.status().as_u16() {
            200 | 201 => Ok(None),
            409 => Ok(Some(
                response
                    .json::<ErrorBody>()
                    .ok()
                    .and_then(|body| body.detail)
                    .unwrap_or_default(),
            )),
            _ => Err(Self::error_from(response)),
        }
    }

    /// Dit au site ce que ce compagnon a fait de ses fichiers de scan (page Tests du GM).
    pub fn report_auctions(&self, reports: &[crate::auctions::ScanReport]) -> Result<()> {
        let response = self
            .authed(self.http.post(self.url("auctions/reports/")))
            .json(&serde_json::json!({ "reports": reports }))
            .send()?;
        if response.status().is_success() {
            Ok(())
        } else {
            Err(Self::error_from(response))
        }
    }

    /// L'état fusionné de mes personnages, pour compléter l'addon de ce PC.
    pub fn state(&self) -> Result<SiteState> {
        let response = self.authed(self.http.get(self.url("state/"))).send()?;
        if response.status().is_success() {
            Ok(response.json()?)
        } else {
            Err(Self::error_from(response))
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use httpmock::prelude::*;

    #[test]
    fn pair_then_import_then_duplicate() {
        let server = MockServer::start();
        server.mock(|when, then| {
            when.method(POST).path("/api/sync/pair/").json_body(serde_json::json!({ "code": "ABC234", "device_name": "PC" }));
            then.status(201).json_body(serde_json::json!({ "token": "tok", "device": { "id": 7, "name": "PC" }, "display_name": "Jordan" }));
        });
        server.mock(|when, then| {
            when.method(POST).path("/api/sync/import/").header("Authorization", "Companion tok").json_body(serde_json::json!({ "code": "WFG1:x" }));
            then.status(201).json_body(serde_json::json!({ "id": 1, "received_at": "2026-12-01T10:00:00Z", "summary": { "applied": 2, "new_recipes": 12 }, "snapshots": [] }));
        });
        server.mock(|when, then| {
            when.method(POST)
                .path("/api/sync/import/")
                .json_body(serde_json::json!({ "code": "WFG1:dup" }));
            then.status(409).json_body(
                serde_json::json!({ "detail": "Ce code a déjà été importé : rien de nouveau." }),
            );
        });
        server.mock(|when, then| {
            when.method(POST).path("/api/sync/import/").json_body(serde_json::json!({ "code": "bad" }));
            then.status(400).json_body(serde_json::json!({ "code": ["Ce texte n'est pas un code d'export de l'addon (il doit commencer par « WFG »)."] }));
        });

        let mut client = SiteClient::new(&server.base_url(), None);
        let paired = client
            .pair(" abc234 ".to_uppercase().as_str(), "PC")
            .unwrap();
        assert_eq!(paired.display_name, "Jordan");
        client.set_token(Some(paired.token));
        let batch = client.import("WFG1:x").unwrap();
        assert_eq!(
            batch.summary.describe(),
            "2 mis à jour, 12 nouvelles recettes"
        );
        assert!(matches!(
            client.import("WFG1:dup"),
            Err(CoreError::Duplicate)
        ));
        match client.import("bad") {
            Err(CoreError::Api {
                status: 400,
                message,
            }) => assert!(message.contains("WFG")),
            other => panic!("{other:?}"),
        }
    }

    #[test]
    fn status_unauthorized_is_explicit() {
        let server = MockServer::start();
        server.mock(|when, then| {
            when.method(GET).path("/api/sync/companion/me/");
            then.status(401).body("");
        });
        let client = SiteClient::new(&server.base_url(), Some("old".into()));
        match client.status() {
            Err(CoreError::Api {
                status: 401,
                message,
            }) => assert!(message.contains("appairage")),
            other => panic!("{other:?}"),
        }
    }

    #[test]
    fn summary_wording() {
        assert_eq!(Summary::default().describe(), "rien de nouveau");
        assert_eq!(
            Summary {
                created: 1,
                refused: 2,
                ..Default::default()
            }
            .describe(),
            "1 créé, 2 refusés"
        );
    }
}
