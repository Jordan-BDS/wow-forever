-- L'instantané du compagnon reste intact. Les index et les quantités en sac restent en mémoire.
local _, ns = ...
local W = {}
ns.Workshop = W
local sortedRecipes = {}

function W.Text(value)
  return (tostring(value or ""):gsub("|", "||"):gsub("[%c]", " "))
end

function W.Fold(value)
  return (tostring(value or ""):lower():gsub("é","e"):gsub("É","e"):gsub("è","e"):gsub("ê","e")
    :gsub("à","a"):gsub("â","a"):gsub("ç","c"):gsub("ô","o"):gsub("î","i"):gsub("û","u"))
end

local function itemCount(id)
  local api = C_Item and C_Item.GetItemCount or GetItemCount
  if not api then return nil end
  local ok, value = pcall(api, id, false, false, false, false)
  if ok then
    value = ns.plain(value)
    if type(value) == "number" and value >= 0 then return value end
  end
end

-- L'absence d'API se distingue de zéro. Ne jamais inclure banque, charges ou banque de composants.
function W.Components(recipe, quantity, offers)
  local casts = math.ceil(quantity / math.max(1, recipe.yieldCount or 1))
  local rows = {}
  for i, part in ipairs(recipe.reagents or {}) do
    local id = part.item_id
    local need = casts * part.count
    local bags = itemCount(id)
    local give = math.max(0, math.min(need, tonumber(offers and offers[tostring(id)]) or 0))
    rows[i] = { id = id, name = part.name, need = need, bags = bags, give = give,
      missing = bags and math.max(0, need - bags), rest = need - give }
  end
  return rows
end

function W.Offer(recipe, quantity, preset)
  local amounts = {}
  for _, r in ipairs(W.Components(recipe, quantity)) do
    if preset == "bags" and r.bags == nil then return nil end
    amounts[tostring(r.id)] = preset == "all" and r.need or preset == "bags" and math.min(r.need, r.bags) or 0
  end
  return amounts
end

local function reconcile(db, book)
  local ack, keep = {}, {}
  for _, result in ipairs(book.results or {}) do ack[result.key] = result end
  db.craftErrors = db.craftErrors or {}
  for _, action in ipairs(db.craftQueue) do
    local result = ack[action.key]
    if not result then
      keep[#keep + 1] = action
    elseif result.error and result.error ~= "" then
      action.error = result.error
      table.insert(db.craftErrors, 1, action)
      db.craftErrors[21] = nil
    end
  end
  db.craftQueue = keep
end

-- Les tables dérivées peuvent se référencer mutuellement, jamais les SavedVariables.
function W.Load()
  local db = ns.db
  db.craftQueue = db.craftQueue or {}
  local book = db.workshop
  W.book = book
  sortedRecipes = {}
  W.jobs, W.characters, W.professions, W.recipes, W.players = {}, {}, {}, {}, {}
  if not book then return end
  reconcile(db, book)
  for _, job in ipairs(book.jobs) do
    W.jobs[job.id] = { id = job.id, name = job.name, slug = job.slug, incomplete = 0, people = 0, known = 0, total = 0 }
  end
  for _, c in ipairs(book.characters) do
    W.characters[c.id] = c
    W.players[c.owner] = W.players[c.owner] or {}
    table.insert(W.players[c.owner], c)
    W.professions[c.id] = {}
    for _, profession in ipairs(c.jobs) do
      local job = W.jobs[profession.job]
      if job then
        local artisan = { char = c, job = job, skill = profession.skill, read = profession.read, spec = profession.spec, recipes = {} }
        W.professions[c.id][job.id] = artisan
        job.people = job.people + 1
      end
    end
  end
  for _, recipe in ipairs(book.recipes) do
    local job = W.jobs[recipe.job]
    if job then
      local entry = { recipe = recipe, job = job, people = {},
        search = W.Fold(recipe.name .. " " .. (recipe.productName or "") .. " " .. (recipe.productNameEn or "")) }
      W.recipes[recipe.id] = entry
      for _, id in ipairs(recipe.makers) do
        local artisan = W.professions[id] and W.professions[id][job.id]
        if artisan then
          table.insert(entry.people, artisan)
          table.insert(artisan.recipes, entry)
        end
      end
      job.total = job.total + 1
      if #entry.people > 0 then job.known = job.known + 1 end
    end
  end
end

-- Le catalogue est déjà alphabétique. Regrouper les recettes par qualité conserve cet ordre à
-- égalité et évite de retrier à chaque mise à jour des présences ou de la recherche.
function W.Recipes(order)
  if order ~= "rare" and order ~= "common" then return W.book.recipes end
  if sortedRecipes[order] then return sortedRecipes[order] end
  local groups, grades, unknown = {}, {}, {}
  for _, recipe in ipairs(W.book.recipes) do
    local grade = ns.Data.PLAN_QUALITY[recipe.id]
    if grade and not groups[grade] then
      groups[grade] = {}
      grades[#grades + 1] = grade
    end
    local group = groups[grade] or unknown
    group[#group + 1] = recipe
  end
  table.sort(grades)
  local result = {}
  for i = 1, #grades do
    local grade = grades[order == "rare" and #grades - i + 1 or i]
    for _, recipe in ipairs(groups[grade]) do result[#result + 1] = recipe end
  end
  for _, recipe in ipairs(unknown) do result[#result + 1] = recipe end
  sortedRecipes[order] = result
  return result
end

function W.Refresh()
  if not W.book then return end
  local byGUID, byName, names = {}, {}, {}
  for _, c in ipairs(W.book.characters) do
    local key = W.Fold(c.name)
    names[key] = (names[key] or 0) + 1
  end
  for _, member in ipairs(ns.Positions.Members()) do
    if member.guid then byGUID[member.guid] = member end
    local key = W.Fold(member.name)
    if names[key] == 1 then
      if byName[key] == nil then byName[key] = member else byName[key] = false end
    end
  end
  W.online, W.alts = {}, {}
  for _, c in ipairs(W.book.characters) do
    local m = byGUID[c.guid]
    local fallback = byName[W.Fold(c.name)]
    if not m and fallback and (not c.guid or c.guid == "" or not fallback.guid)
      and (not fallback.class or fallback.class == c.class:upper()) then m = fallback end
    if c.guid == ns.char.guid then m = { name = c.name, sender = c.name, guid = c.guid } end
    if m then W.online[c.id], W.alts[c.owner] = m, m end
  end
  for _, job in pairs(W.jobs) do job.incomplete = 0 end
  for _, group in pairs(W.professions) do
    for _, a in pairs(group) do
      a.stale = not a.read or a.read == 0 or ns.now() - a.read > W.book.maxAge
      if a.stale then
        a.job.incomplete = a.job.incomplete + 1
      end
    end
  end
end

function W.Peer(c)
  return W.online[c.id] or W.alts[c.owner]
end

function W.Status(r)
  if #r.people > 0 then return "known" end
  if r.job.incomplete > 0 or r.job.people == 0 or ns.now() - W.book.at > W.book.maxAge then return "unknown" end
  return "missing"
end

function W.Pending(order)
  for _, op in ipairs(ns.db.craftQueue) do
    if op.account == W.book.account and op.order == order then return op end
  end
end

function W.Queue(op)
  local db = ns.db
  if not W.book or not ns.char or db.settings.excluded[ns.char.guid] then
    return nil, "Active la synchronisation de ce personnage dans Collecte."
  end
  if #db.craftQueue >= 40 then return nil, "File pleine. Complète depuis le site, jeu fermé." end
  if op.order and W.Pending(op.order) then return nil, "Une action attend déjà la synchronisation." end
  db.craftSerial = (db.craftSerial or 0) + 1
  op.key = db.installId .. ":" .. ns.now() .. ":" .. db.craftSerial
  op.guid, op.account, op.client = ns.char.guid, W.book.account, op.client or ns.char.name
  table.insert(db.craftQueue, 1, op)
  return op
end

function W.Withdraw(op)
  if op.exported then return nil, "Action déjà exportée. Actualise depuis le site." end
  for i, queued in ipairs(ns.db.craftQueue) do
    if queued == op then return table.remove(ns.db.craftQueue, i) end
  end
  return nil, "Cette action n'est plus en attente."
end

function W.Export()
  local actions = ns.Json.array()
  for _, op in ipairs(ns.db.craftQueue or {}) do
    if W.book and op.account == W.book.account and not ns.db.settings.excluded[op.guid] then
      -- Ne pas renvoyer les notes et composants des autres joueurs pour un changement d'état.
      local out = { key = op.key, guid = op.guid, account = op.account, action = op.action,
        order = op.order, version = op.version }
      if op.action == "create" then
        out.recipe, out.qty, out.target, out.note = op.recipe, op.qty, op.target, op.note
        out.supplied, out.materials = op.supplied, op.materials
      end
      actions[#actions + 1] = out
    end
  end
  return #actions > 0 and actions or nil
end

function W.MarkExported(actions)
  local sent = {}
  for _, action in ipairs(actions) do sent[action.key] = true end
  for _, op in ipairs(ns.db.craftQueue) do
    if sent[op.key] then op.exported = true end
  end
end

ns.RegisterCollector({
  name = "workshop",
  events = { BAG_UPDATE_DELAYED = true, BAG_UPDATE = true, GUILD_ROSTER_UPDATE = true, PLAYER_REGEN_ENABLED = true },
  onLogin = W.Load,
  onEvent = function(_, event)
    if not ns.UI.Shown("workshop") or not W.Redraw then return end
    local bags = event == "BAG_UPDATE_DELAYED" or event == "BAG_UPDATE"
    ns.Debounce(bags and "workshop.bags" or "workshop.roster", .25, function()
      if ns.UI.Shown("workshop") then ns.Safe("workshop.refresh", W.Redraw, bags) end
    end)
  end,
})
