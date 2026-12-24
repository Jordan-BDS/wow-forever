-- Base sauvegardée (WoWForeverGuildeDB, niveau compte) : schéma, migrations, entrée par personnage, erreurs bornées.
local ADDON, ns = ...

local Store = {}
ns.Store = Store

Store.DB_VERSION = 1

local function now()
  return (GetServerTime and GetServerTime()) or time()
end
ns.now = now

local function newInstallId()
  local chars = "abcdefghijklmnopqrstuvwxyz0123456789"
  local out = {}
  for i = 1, 16 do
    local k = math.random(1, #chars)
    out[i] = chars:sub(k, k)
  end
  return table.concat(out)
end

function Store.Init()
  local db = WoWForeverGuildeDB
  if type(db) ~= "table" then
    db = {}
    WoWForeverGuildeDB = db
  end
  db.version = db.version or Store.DB_VERSION
  db.installId = db.installId or newInstallId()
  db.characters = db.characters or {}
  db.errors = db.errors or {}
  db.reports = db.reports or {}
  Store.SplitReports(db)
  db.settings = db.settings or {}
  local s = db.settings
  if s.sharePlaytime == nil then s.sharePlaytime = false end
  if s.shareTrades == nil then s.shareTrades = true end
  if s.announceDeaths == nil then s.announceDeaths = true end
  if s.showDeaths == nil then s.showDeaths = true end
  if s.showKills == nil then s.showKills = s.showDeaths end
  if s.soundDeaths == nil then s.soundDeaths = true end
  if s.showLevels == nil then s.showLevels = true end
  if s.announceLevels == nil then s.announceLevels = true end
  if s.soundLevels == nil then s.soundLevels = true end
  if s.reloadReminder == nil then s.reloadReminder = true end
  if s.scanReload == nil then s.scanReload = true end
  if s.sharePosition == nil then s.sharePosition = true end
  if s.minimapDots == nil then s.minimapDots = true end
  if s.minimapButton == nil then s.minimapButton = true end
  if s.gankAlerts == nil then s.gankAlerts = true end
  if s.rosterMyZone == nil then s.rosterMyZone = false end
  if s.wantedAlerts == nil then s.wantedAlerts = true end
  if s.bountyPlates == nil then s.bountyPlates = true end
  if s.bountyAlerts == nil then s.bountyAlerts = true end
  if s.showStreaks == nil then s.showStreaks = true end
  if s.soundStreaks == nil then s.soundStreaks = true end
  if type(s.notices) ~= "table" then s.notices = {} end
  local n = s.notices
  n.scale = math.max(75, math.min(150, tonumber(n.scale) or 100))
  n.opacity = math.max(20, math.min(100, tonumber(n.opacity) or 95))
  n.duration = math.max(50, math.min(200, tonumber(n.duration) or 100))
  if n.compact == nil then n.compact = true end
  if n.animate == nil then n.animate = true end
  s.excluded = s.excluded or {}
  db.history = db.history or {} -- derniers décès et victoires annoncés, niveau compte (onglet Historique)
  db.wanted = db.wanted or {} -- têtes mises à prix, niveau compte (donnée de guilde, pas de personnage)
  db.bounties = db.bounties or {} -- primes posées à la main, niveau compte (clé = identifiant de la prime)
  -- Migrations futures : if db.version < 2 then ... end
  db.version = Store.DB_VERSION
  ns.db = db
  return db
end

--- Entrée d'un personnage, créée au besoin.
function Store.Character(guid)
  local db = ns.db
  local entry = db.characters[guid]
  if not entry then
    local t = now()
    entry = {
      guid = guid, created_at = t, counting_since = t, updated_at = t,
      counters = {}, journal = {}, events = {}, previous_guids = {}, mobs = {},
      professions = {}, gear = {}, reputations = {}, attunements = {}, lockouts = {}, pvp = {}, talents = {},
    }
    db.characters[guid] = entry
  end
  entry.counters = entry.counters or {}
  entry.journal = entry.journal or {}
  entry.events = entry.events or {}
  entry.previous_guids = entry.previous_guids or {}
  entry.mobs = entry.mobs or {}
  return entry
end

--- Candidat à un transfert / renommage : même classe, même race, niveau inférieur ou égal, GUID différent.
function Store.FindTransferCandidate(guid, class, race, level)
  local best
  for otherGuid, entry in pairs(ns.db.characters) do
    if otherGuid ~= guid and entry.class == class and entry.race == race and (entry.level or 0) <= level then
      if not best or (entry.updated_at or 0) > (best.updated_at or 0) then best = entry end
    end
  end
  return best
end

--- Fusionne l'ancienne entrée dans la nouvelle (compteurs, journal, événements) et garde l'ancien GUID.
function Store.Merge(newEntry, oldEntry)
  for key, value in pairs(oldEntry.counters or {}) do
    if newEntry.counters[key] == nil then newEntry.counters[key] = value end
  end
  for day, snapshot in pairs(oldEntry.journal or {}) do
    if newEntry.journal[day] == nil then newEntry.journal[day] = snapshot end
  end
  newEntry.mobs = newEntry.mobs or {}
  for key, old in pairs(oldEntry.mobs or {}) do
    local mine = newEntry.mobs[key]
    if mine then
      mine.n = (mine.n or 0) + (old.n or 0)
      mine.first = math.min(mine.first or old.first or 0, old.first or mine.first or 0)
      mine.last = math.max(mine.last or 0, old.last or 0)
      mine.name = mine.name or old.name
    else
      newEntry.mobs[key] = old
    end
  end
  for _, event in ipairs(oldEntry.events or {}) do table.insert(newEntry.events, event) end
  table.sort(newEntry.events, function(a, b) return (a.t or 0) < (b.t or 0) end)
  table.insert(newEntry.previous_guids, oldEntry.guid)
  for _, previous in ipairs(oldEntry.previous_guids or {}) do table.insert(newEntry.previous_guids, previous) end
  newEntry.counting_since = math.min(newEntry.counting_since or now(), oldEntry.counting_since or now())
  ns.db.characters[oldEntry.guid] = nil
end

function Store.LogError(where, err)
  local db = ns.db
  if not db then return end
  table.insert(db.errors, { t = now(), where = where, error = tostring(err), addon = ns.VERSION })
  while #db.errors > ns.Data.MAX_ERRORS do table.remove(db.errors, 1) end
end

-- Relevés (0.7.21) : le diagnostic `/mf api`, le journal des kills de la session, le relevé `/mf ventes`. Ce ne
-- sont pas des erreurs : rangés à part, ils ne chassent plus les vraies erreurs de leur liste (un journal des
-- kills par déconnexion la remplissait) et ne comptent plus dans « N erreur(s) ». Ils partent au site avec elles,
-- sous la même forme (cf. Export.BuildPayload).
Store.REPORT_KINDS = { diagnostic = true, vh = true, ventes = true }

--- Ne garde que les REPORTS_KEPT derniers relevés de chaque sorte.
local function trimReports(reports)
  local kept = {}
  for i = #reports, 1, -1 do
    local kind = reports[i].where
    kept[kind] = (kept[kind] or 0) + 1
    if kept[kind] > ns.Data.REPORTS_KEPT then table.remove(reports, i) end
  end
end

function Store.LogReport(kind, text)
  local db = ns.db
  if not db then return end
  table.insert(db.reports, { t = now(), where = kind, error = tostring(text), addon = ns.VERSION })
  trimReports(db.reports)
end

--- Les relevés rangés avec les erreurs par une version d'avant la 0.7.21 passent dans leur liste.
function Store.SplitReports(db)
  local errors = {}
  for _, e in ipairs(db.errors) do
    if type(e) == "table" and Store.REPORT_KINDS[e.where] then
      table.insert(db.reports, e)
    else
      errors[#errors + 1] = e
    end
  end
  if #errors == #db.errors then return end
  db.errors = errors
  table.sort(db.reports, function(a, b) return (a.t or 0) < (b.t or 0) end)
  trimReports(db.reports)
end

function Store.IsExcluded(guid)
  return ns.db and ns.db.settings.excluded[guid] == true
end
