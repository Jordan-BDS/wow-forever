-- Code d'export : WFG1:<adler32 du JSON, 8 hex>:<base64 du JSON compressé en DEFLATE brut>.
-- Exactement le format décodé par le site (backend/apps/gamesync/format.py).
local ADDON, ns = ...

local Export = {}
ns.Export = Export

Export.FORMAT_VERSION = 1

local function deflate()
  return (LibStub and LibStub:GetLibrary("LibDeflate", true)) or LibDeflate
end

local function professionList(entry)
  local list = ns.Json.array()
  for _, prof in pairs(entry.professions or {}) do
    local item = { id = prof.id, line = prof.line, skill = prof.skill, max = prof.max, spec = prof.spec }
    if prof.recipes then
      local recipes = ns.Json.array()
      for _, id in ipairs(prof.recipes) do recipes[#recipes + 1] = id end
      item.recipes = recipes
      item.read_at = prof.read_at
    end
    list[#list + 1] = item
  end
  table.sort(list, function(a, b) return (a.id or 0) < (b.id or 0) end)
  return list
end

local function arrayOf(t)
  local out = ns.Json.array()
  for _, v in ipairs(t or {}) do out[#out + 1] = v end
  return out
end

--- Représentation d'un personnage telle qu'attendue par le site.
function Export.Character(entry, settings)
  local c = {
    guid = entry.guid,
    name = entry.name,
    surname = entry.surname,
    realm = entry.realm,
    class = entry.class,
    race = entry.race,
    level = entry.level,
    spec_tab = entry.spec_tab,
    exported_at = entry.updated_at,
    counting_since = entry.counting_since,
    seed = entry.seed, -- marque du compagnon : ce que ce fichier contient déjà des autres installations

    gear = entry.gear,
    talents = entry.talents,
    professions = professionList(entry),
    reputations = entry.reputations,
    attunements = entry.attunements,
    lockouts = arrayOf(entry.lockouts),
    pvp = entry.pvp,
    counters = entry.counters,
    mobs = entry.mobs,
    journal = entry.journal,
    events = arrayOf(entry.events),
    previous_guids = arrayOf(entry.previous_guids),
  }
  if settings and settings.sharePlaytime then c.played = entry.played end
  return c
end

--- Identité du client de jeu, pour que le site refuse les exports venant de Retail ou Classic :
--- seul WoW Forever (interface 16001) est accepté. Lecture sous pcall : l'API peut manquer hors du jeu.
--- Sans GetBuildInfo, le champ est omis.
local function clientInfo()
  if type(GetBuildInfo) ~= "function" then return nil end
  local ok, version, build, _, toc = pcall(GetBuildInfo)
  if not ok then return nil end
  local client = { version = version, build = build, toc = toc }
  if type(WOW_PROJECT_ID) == "number" then client.project = WOW_PROJECT_ID end
  return client
end

--- Les erreurs puis les relevés (diagnostic, journal des kills, ventes), dans le seul champ `errors` que le site
--- connaît : il reconnaît les relevés à leur `where`. Il n'en lit que les MAX_ERRORS dernières lignes : les
--- relevés, placés en fin de liste, y tiennent toujours, et ce sont les erreurs les plus anciennes qui cèdent.
local function errorsAndReports(db)
  local out = ns.Json.array()
  local errors, reports = db.errors or {}, db.reports or {}
  for i = math.max(1, #errors - (ns.Data.MAX_ERRORS - #reports) + 1), #errors do out[#out + 1] = errors[i] end
  for _, report in ipairs(reports) do out[#out + 1] = report end
  return out
end

function Export.BuildPayload(db, ts)
  local characters = ns.Json.array()
  local guids = {}
  for guid, entry in pairs(db.characters) do
    if entry.name and not db.settings.excluded[guid] then guids[#guids + 1] = guid end
  end
  table.sort(guids)
  for _, guid in ipairs(guids) do
    characters[#characters + 1] = Export.Character(db.characters[guid], db.settings)
  end
  return {
    v = Export.FORMAT_VERSION,
    addon = ns.VERSION,
    install = db.installId,
    exported_at = ts or ns.now(),
    client = clientInfo(),
    characters = characters,
    crafts = ns.Workshop and ns.Workshop.Export() or nil,
    bounties = ns.Bounties and ns.Bounties.Export() or nil, -- primes posées en jeu, les miennes et celles reçues
    trades = ns.Trades and ns.Trades.Export() or nil, -- mes achats et ventes à l'hôtel des ventes
    errors = errorsAndReports(db),
  }
end

local function hex32(n)
  return string.format("%04x%04x", math.floor(n / 65536), n % 65536)
end

function Export.Encode(payload)
  local lib = deflate()
  local json = ns.Json.encode(payload)
  local compressed = lib:CompressDeflate(json, { level = 7 })
  return string.format("WFG%d:%s:%s", Export.FORMAT_VERSION, hex32(lib:Adler32(json)), ns.Base64.encode(compressed))
end

--- Construit le code depuis la base, le mémorise (lu par le compagnon dans SavedVariables) et le renvoie.
function Export.Build(ts)
  local db = ns.db
  local payload = Export.BuildPayload(db, ts)
  local code = Export.Encode(payload)
  if payload.crafts then ns.Workshop.MarkExported(payload.crafts) end
  db.export = code
  db.export_at = ts or ns.now()
  return code
end

--- Noms des personnages présents dans le code, pour la fenêtre d'export.
function Export.Describe(db)
  local included, excluded = {}, {}
  for guid, entry in pairs(db.characters) do
    if entry.name then
      if db.settings.excluded[guid] then excluded[#excluded + 1] = entry.name else included[#included + 1] = entry.name end
    end
  end
  table.sort(included)
  table.sort(excluded)
  return included, excluded
end
