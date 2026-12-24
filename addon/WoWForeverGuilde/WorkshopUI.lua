-- Fenêtre 700 × 512 de /mf. Les listes sont paginées et les lignes réutilisées.
local _, ns = ...
local UI, W = ns.UI, ns.Workshop
local gold, dim, green, red = "ffd17a", "b4c5c3", "80e7a6", "ff9f80"
local inset = { .045, .08, .09 }
local pages = { "Recettes", "Artisans", "Manquantes", "Demandes" }
local sortNames = { name = "Nom (A-Z)", rare = "Rareté décroissante", common = "Rareté croissante" }
local grades = {
  [0] = { "9d9d9d", "Médiocre" }, { "ffffff", "Commun" }, { "1eff00", "Inhabituel" },
  { "0070dd", "Rare" }, { "a335ee", "Épique" }, { "ff8000", "Légendaire" },
}
local labels = { open = "Ouverte", taken = "Prise en charge", delivered = "Livrée", cancelled = "Annulée",
  create = "Nouvelle demande", take = "Prendre", release = "Rendre", deliver = "Livrer", cancel = "Annuler" }
local general = { all = "Tous fournis", partial = "Une partie", none = "Aucun" }
local view, job, first, selected, quick, offset = 1, nil, 1, nil, false, 1
local panel, edit, render, detail, editor, confirm, selectView
local text = W.Text

local function colored(rgb, value)
  return "|cff" .. rgb .. value .. "|r"
end

local function planGrade(recipe)
  return grades[ns.Data.PLAN_QUALITY[recipe.id]]
end

local function at(f, x, y)
  f:SetPoint("TOPLEFT", x, -y)
  return f
end

local function button(parent, label, x, y, width, click, style)
  local b = at(UI.MakeButton(parent, label, width, style), x, y)
  b:SetScript("OnClick", click)
  return b
end

local function dropdown(parent, x, width, click)
  local b = button(parent, "", x, 70, width, click)
  local arrow = UI.Icon(b, "arrow", width - 26, 4, 18)
  if arrow.SetRotation then arrow:SetRotation(-math.pi / 2) end
  return b
end

local function box(parent, x, y, w, h)
  local f = at(CreateFrame("Frame", nil, parent, "BackdropTemplate"), x, y)
  f:SetSize(w, h)
  UI.Surface(f, inset)
  return f
end

local function input(parent, x, y, width, max, number)
  local b = at(CreateFrame("EditBox", nil, parent, "InputBoxTemplate"), x, y)
  b:SetSize(width, 24)
  b:SetAutoFocus(false)
  b:SetMaxLetters(max)
  if number then b:SetNumeric(true) end
  b:SetScript("OnEnterPressed", b.ClearFocus)
  b:SetScript("OnEscapePressed", b.ClearFocus)
  return b
end

local function artwork(recipe)
  local icon = recipe and recipe.icon
  return "Interface\\Icons\\" .. (icon and icon ~= "" and icon or "INV_Misc_Book_09")
end

local function tip(b, id, item)
  b:SetScript("OnEnter", function(self)
    if not GameTooltip then return end
    GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
    if item and GameTooltip.SetItemByID then GameTooltip:SetItemByID(id)
    elseif not item and GameTooltip.SetSpellByID then GameTooltip:SetSpellByID(id)
    elseif GameTooltip.SetHyperlink then GameTooltip:SetHyperlink((item and "item:" or "spell:") .. id) end
    GameTooltip:Show()
  end)
  b:SetScript("OnLeave", function() if GameTooltip then GameTooltip:Hide() end end)
end

local function itemIcon(texture, id)
  local api = C_Item and C_Item.GetItemIconByID or GetItemIcon
  texture:SetTexture((api and ns.plain(api(id))) or "Interface\\Icons\\INV_Misc_QuestionMark")
end

local function amount(row)
  if not row.bags then return colored(dim, "?") end
  return colored(row.missing == 0 and green or row.bags == 0 and red or gold, row.bags)
end

local function makerName(c)
  return ns.ClassColored(text(c.name), c.class:upper())
end

local function online(c)
  if W.online[c.id] then return colored(green, "En ligne") end
  local alt = W.Peer(c)
  return alt and colored(green, "Sur " .. text(alt.name)) or colored(dim, "Hors ligne")
end

local function connectionCount(entry)
  local n = 0
  for _, a in ipairs(entry.people) do if W.Peer(a.char) then n = n + 1 end end
  return n
end

local function findRecipe(entry)
  view, job, quick = 1, entry.job.id, false
  panel.search:SetText("")
  selected, offset, first = entry, 1, 1
  render(true)
end

local function matching(row, q)
  if job and row.job ~= job then return false end
  if quick and not row.match then return false end
  return q == "" or W.Fold(row.search):find(q, 1, true)
end

local function listRows()
  local rows, q = {}, W.Fold(panel.search:GetText())
  local function push(row)
    if matching(row, q) then rows[#rows + 1] = row end
  end
  if view == 2 then
    for _, group in pairs(W.professions) do
      for _, a in pairs(group) do
        local c = a.char
        local search = c.name .. " " .. a.job.name .. " " .. (a.spec or "")
        if q ~= "" then
          for _, e in ipairs(a.recipes) do
            if e.search:find(q, 1, true) then search = q break end
          end
        end
        push({ key = a, job = a.job.id, match = W.Peer(c), search = search, name = c.name,
          label = makerName(c) .. colored(dim, " · " .. text(a.job.name)), right = colored(W.Peer(c) and green or dim, a.skill) })
      end
    end
    table.sort(rows, function(a, b)
      if a.key.skill ~= b.key.skill then return a.key.skill > b.key.skill end
      return a.name < b.name
    end)
  elseif view == 4 then
    local function order(o)
      if o.account and o.account ~= W.book.account then return end
      local entry = W.recipes[o.recipe]
      local name = entry and entry.recipe.name or ("Recette " .. tostring(o.recipe))
      local own = o.requester == W.book.account or o.action == "create"
      local status = o.error and colored(red, "Refusée")
        or o.action and colored(gold, o.exported and "Exportée" or "En attente") or labels[o.status]
      push({ key = o, job = entry and entry.job.id, match = own, search = name .. " " .. (o.client or ""),
        recipe = entry and entry.recipe, label = text(o.client) .. " · " .. text(name), right = status })
    end
    for _, o in ipairs(ns.db.craftQueue) do order(o) end
    for _, o in ipairs(ns.db.craftErrors) do order(o) end
    for _, o in ipairs(W.book.orders) do if not W.Pending(o.id) then order(o) end end
  else
    for _, recipe in ipairs(W.Recipes(ns.db.settings.recipeSort)) do
      local e = W.recipes[recipe.id]
      if e and (not job or job == recipe.job) and (view ~= 3 or #e.people == 0) then
        local status, n = W.Status(e), connectionCount(e)
        local search = e.search .. " " .. e.job.name
        if q ~= "" then
          for _, a in ipairs(e.people) do search = search .. " " .. a.char.name end
        end
        local right = status == "missing" and colored(red, "Manquante") or status == "unknown" and colored(gold, "À vérifier")
          or colored(n > 0 and green or dim, n .. " / " .. #e.people)
        push({ key = e, job = recipe.job, recipe = recipe, label = text(recipe.name), right = right,
          search = search, match = (view == 3 and status == "unknown") or n > 0 })
      end
    end
  end
  return rows
end

local function page(container, size, entries, start, set)
  local last = math.max(1, math.ceil(#entries / size))
  local current = math.ceil(start / size)
  container.page:SetText(last > 1 and (current .. " / " .. last) or "")
  if last == 1 then container.prev:Hide() container.next:Hide() return end
  container.prev:Show()
  container.next:Show()
  container.prev:SetEnabled(current > 1)
  container.next:SetEnabled(current < last)
  container.prev:SetScript("OnClick", function() set(start - size) end)
  container.next:SetScript("OnClick", function() set(start + size) end)
end

local function pageButtons(f, x, y)
  f.prev = button(f, "<", x, y, 24, nil, "quiet")
  f.next = button(f, ">", x + 83, y, 24, nil, "quiet")
  f.page = UI.Label(f, "", x + 26, y + 6, 55, nil, "CENTER")
end

local function action(b, label, click, style)
  b:Show()
  b:SetText(label)
  b:SetScript("OnClick", click)
  UI.PaintButton(b, style or "primary")
end

local function orderDetail(o)
  local d = panel.info
  local e = W.recipes[o.recipe]
  if e then action(d.openRecipe, "Voir la recette", function() findRecipe(e) end, "quiet") end
  local craft = o.crafter and W.characters[o.crafter]
  local target = W.characters[o.target]
  local own = o.requester == W.book.account
  local assigned = craft and craft.owner == W.book.account
  d.title:SetText((o.qty or 1) .. " × " .. text(e and e.recipe.name or o.recipe))
  d.sub:SetText(text(o.client) .. "  →  " .. text((craft or target or {}).name or "Guilde"))
  d.image:SetTexture(artwork(e and e.recipe))
  local status = o.error and colored(red, "Action refusée") or o.action and colored(gold, labels[o.action] .. " · en attente")
    or colored(green, labels[o.status])
  d.body:SetText(status)
  if o.error or (o.note and o.note ~= "") then
    action(d.note, o.error and "Motif du refus" or "Lire la note", function()
      edit.current, edit.accept = nil, nil
      edit.form:Hide()
      edit.title:SetText(o.error and "Action refusée" or "Détail de la demande")
      edit.review:SetText(d.title:GetText() .. "\n" .. d.sub:GetText() .. "\n\n"
        .. (o.error and colored(red, text(o.error)) .. "\n\n" or "") .. text(o.note))
      edit.review:Show()
      edit.problem:SetText("")
      edit.next:Hide()
      edit.back:SetText("Fermer")
      edit.back:SetScript("OnClick", function() edit:Hide() end)
      edit:Show()
    end, "normal")
  end
  local rows = {}
  for _, part in ipairs(o.components or {}) do
    local label = part.supplied and (part.supplied .. "/" .. part.count .. " · reste " .. part.remaining) or "Non précisé"
    rows[#rows + 1] = { text = text(part.name), value = label, item = part.item_id }
  end
  if #rows == 0 and e then
    for _, r in ipairs(W.Components(e.recipe, o.qty or 1, o.supplied)) do
      local amounts = o.supplied and (r.give .. "/" .. r.need .. " · reste " .. r.rest) or "—"
      rows[#rows + 1] = { text = text(r.name), value = amounts, item = r.id }
    end
  end
  d.caption:SetText("Composants promis · " .. (general[o.materials] or "Détail"))
  if o.action then
    panel.hint:SetText(o.error and "Action refusée par le site." or o.exported and "Actualise depuis le site, jeu fermé."
      or "Envoi au /reload ou à la déconnexion.")
    if o.error then
      action(panel.main, "Masquer le refus", function()
        for i, err in ipairs(ns.db.craftErrors) do if err == o then table.remove(ns.db.craftErrors, i) break end end
        selectView(4)
      end, "normal")
    elseif not o.exported then
      action(panel.main, "Retirer de la file", function()
        confirm("Retirer cette action de la file ?", function() return W.Withdraw(o) end,
          "L’action locale sera supprimée avant l’envoi au site.")
      end, "danger")
    end
    return rows
  end
  local function change(kind)
    return function()
      confirm(labels[kind] .. " cette commande ?", function()
        return W.Queue({ action = kind, order = o.id, version = o.version, recipe = o.recipe, qty = o.qty,
          note = o.note, client = o.client, components = o.components, materials = o.materials, target = o.target,
          requester = o.requester, crafter = o.crafter })
      end)
    end
  end
  panel.hint:SetText("Commande #" .. o.id .. " · " .. labels[o.status])
  if o.status == "open" and not own and e then
    for _, a in ipairs(e.people) do
      if a.char.guid == ns.char.guid and (not o.target or o.target == a.char.id) then
        action(panel.main, "Je m'en occupe", change("take"))
      end
    end
  end
  if o.status == "taken" and (assigned or own) then
    action(panel.main, "Confirmer la livraison", change("deliver"))
    if assigned then action(panel.other, "Rendre", change("release"), "normal") end
  end
  if own and (o.status == "open" or o.status == "taken") then
    action(panel.other, "Annuler", change("cancel"), "danger")
  end
  local peer
  if not own then peer = W.alts[o.requester]
  elseif craft or target then peer = W.Peer(craft or target) end
  if peer and peer.guid ~= ns.char.guid then
    action(d.link, "Chuchoter", function()
      ns.MapUI.Whisper(peer, "Salut ! Tu es dispo pour la commande de " .. text(e and e.recipe.name or "craft") .. " ?")
    end, "normal")
  end
  return rows
end

local function recipeDetail(e)
  local d, r = panel.info, e.recipe
  local grade = planGrade(r)
  local kind = e.job.slug == "enchanting" and "Formule" or "Plan"
  d.grade:SetText(grade and (kind .. " · " .. colored(grade[1], grade[2])) or colored(dim, "Rareté inconnue"))
  d.grade:Show()
  d.title:SetText(text(r.name))
  d.image:SetTexture(artwork(r))
  d.sub:SetText(text(e.job.name) .. (r.product and (" · " .. r.yieldCount .. " par fabrication") or " · en personne"))
  local status = W.Status(e)
  local rows = {}
  if status ~= "known" then
    local message = status == "unknown" and colored(gold, "À vérifier · relevé incomplet ou ancien.")
      or colored(red, "Manquante au dernier relevé.")
    d.body:SetText(message .. "\n\n" .. e.job.known .. " / " .. e.job.total .. " recettes connues.")
    panel.hint:SetText(e.job.people == 0 and "Aucun artisan recensé pour ce métier."
      or "Relevés absents ou anciens · " .. e.job.incomplete)
    action(panel.main, "Voir les artisans", function() selectView(2, e.job.id) end, "normal")
  else
    local summary = {}
    for i, c in ipairs(W.Components(r, 1)) do
      if i <= 2 then summary[i] = amount(c) .. "/" .. c.need .. "  " .. text(c.name) end
    end
    if #r.reagents > 2 then summary[3] = colored(gold, "+ " .. (#r.reagents - 2) .. " autres composants") end
    d.body:SetText(#summary > 0 and table.concat(summary, "\n") or colored(dim, "Composants non renseignés"))
    panel.hint:SetText(connectionCount(e) .. " / " .. #e.people .. " en ligne · sacs / requis")
    action(panel.main, e.job.slug == "enchanting" and "Demander cet enchantement" or "Demander ce craft",
      function() editor(e) end)
  end
  if #r.reagents > 0 then
    action(panel.other, "Composants (" .. #r.reagents .. ")", function() editor(e, true) end, "normal")
  end
  d.caption:SetText("Artisans de la guilde")
  if status ~= "known" then
    d.caption:SetText(status == "unknown" and "Relevés à actualiser" or "Aucun artisan ne connaît la recette")
    for _, group in pairs(W.professions) do
      local a = group[e.job.id]
      if a and (a.stale or ns.now() - W.book.at > W.book.maxAge) then
        rows[#rows + 1] = { text = makerName(a.char) .. " · " .. a.skill, label = "Voir",
          priority = 1, id = a.char.id, click = function() selectView(2, a.job.id, a.char.name) end }
      end
    end
  end
  for _, a in ipairs(e.people) do
    local c, peer = a.char, W.Peer(a.char)
    rows[#rows + 1] = { text = makerName(c) .. " " .. a.skill .. " · " .. online(c),
      label = "Chuchoter", priority = W.online[c.id] and 1 or peer and 2 or 3, id = c.id,
      click = peer and c.owner ~= W.book.account and function()
        local via = W.online[c.id] and "" or " avec " .. text(c.name)
        ns.MapUI.Whisper(peer, "Salut ! Tu pourrais me faire " .. text(r.name) .. via .. " ?")
      end or nil }
  end
  table.sort(rows, function(a,b)
    if a.priority ~= b.priority then return a.priority < b.priority end
    return a.id < b.id
  end)
  return rows
end

local function artisanDetail(a)
  local d, c = panel.info, a.char
  d.title:SetText(makerName(c))
  d.image:SetTexture(artwork(a.recipes[1] and a.recipes[1].recipe))
  d.sub:SetText(text(a.job.name) .. " · " .. a.skill .. " / 300")
  d.body:SetText(online(c) .. "  " .. text(a.spec) .. "\n" .. (a.read > 0 and "Relevé · " .. UI.Ago(a.read)
    or "Relevé à effectuer"))
  d.caption:SetText("Recettes connues (" .. #a.recipes .. ")")
  panel.hint:SetText("Recettes synchronisées · " .. #a.recipes)
  local peer = W.Peer(c)
  if peer and c.owner ~= W.book.account then
    action(panel.other, "Chuchoter", function() ns.MapUI.Whisper(peer) end, "normal")
  end
  action(panel.main, "Voir ses recettes", function() selectView(1, a.job.id, c.name) end)
  local rows = {}
  for _, e in ipairs(a.recipes) do
    rows[#rows + 1] = {text = text(e.recipe.name), label = "Voir", click = function() findRecipe(e) end}
  end
  return rows
end

detail = function()
  local d = panel.info
  panel.main:Hide()
  panel.other:Hide()
  d.link:Hide()
  d.note:Hide()
  d.openRecipe:Hide()
  d.grade:Hide()
  for _, line in ipairs(d.lines) do line:Hide() end
  if not selected then
    d:Hide()
    if not W.book then
      panel.hint:SetText("Catalogue à récupérer, jeu fermé.")
    elseif #W.book.recipes == 0 and (view == 1 or view == 3) then
      panel.hint:SetText("Catalogue reçu sans recettes.")
    else
      panel.hint:SetText("Aucun résultat pour cette sélection.")
    end
    return
  end
  d:Show()
  local lines
  if view == 2 then lines = artisanDetail(selected)
  elseif view == 4 then lines = orderDetail(selected)
  else lines = recipeDetail(selected) end
  page(d, 3, lines, offset, function(start) offset = start detail() end)
  for i, line in ipairs(d.lines) do
    local data = lines[offset + i - 1]
    if data then
      line:Show()
      line.name:SetText(data.text)
      line.value:SetText(data.value or "")
      if data.click then action(line.click, data.label, data.click, "normal") else line.click:Hide() end
      if data.item then tip(line, data.item, true) else line:SetScript("OnEnter", nil) end
    end
  end
end

render = function(locate)
  if not panel then return end
  local ready = W.book and (#W.book.recipes > 0 or view == 2 or view == 4)
  for i, tab in ipairs(panel.tabs) do UI.PaintButton(tab, view == i and "active" or "quiet") end
  local active = 0
  if W.book then
    for _, o in ipairs(W.book.orders) do
      if o.status == "taken" or o.status == "open" then active = active + 1 end
    end
    for _, op in ipairs(ns.db.craftQueue) do
      if op.account == W.book.account and op.action == "create" then active = active + 1 end
    end
  end
  panel.tabs[4]:SetText(active > 0 and ("Demandes (" .. active .. ")") or "Demandes")
  panel.placeholder:SetText(colored(dim, view == 4 and "Demandeur, recette…" or "Recette, objet, artisan…"))
  panel.scan:SetText(W.book and "Catalogue du site · " .. UI.Ago(W.book.at) or "Catalogue non synchronisé")
  panel.job:SetText(job and text(W.jobs[job].name) or "Tous les métiers")
  local recipes = view == 1 or view == 3
  if recipes then
    panel.sort:SetText(sortNames[ns.db.settings.recipeSort] or sortNames.name)
    panel.sort:Show()
  else
    panel.sort:Hide()
    panel.sortList:Hide()
  end
  panel.search:SetWidth(recipes and 176 or 343)
  panel.placeholder:SetWidth(recipes and 166 or 330)
  panel.quick:SetText(view == 4 and "Mes demandes" or view == 3 and "À vérifier" or "En ligne")
  UI.PaintButton(panel.quick, quick and "active" or "quiet")
  panel.col1:SetText(view == 2 and "Personnage · métier" or view == 4 and "Demandeur · recette" or "Recette")
  panel.col2:SetText(({ "En ligne / total", "Compétence", "État", "Suivi" })[view])
  local rows = ready and listRows() or {}
  if locate then
    for i, row in ipairs(rows) do if row.key == selected then first = i - (i - 1) % 7 end end
  end
  if first > #rows then first = 1 end
  if not locate or not rows[first] then selected = rows[first] and rows[first].key offset = 1 end
  local found = false
  for index = first, first + 6 do if rows[index] and rows[index].key == selected then found = true end end
  if not found then selected = rows[first] and rows[first].key offset = 1 end
  local emptyText = "Aucun résultat."
  if not W.book then
    emptyText = "Pour recevoir le catalogue de guilde\n\n" ..
      "1. Quitte complètement WoW.\n" ..
      "2. Dans le compagnon, ouvre Aperçu et clique sur « Récupérer » (en 0.9.0, « Compléter depuis le site »).\n" ..
      "3. Relance WoW et tape /mf metiers.\n\n" ..
      "Un /reload envoie tes données au site, sans récupérer le catalogue."
  elseif not ready then
    emptyText = "Le catalogue reçu du site ne contient aucune recette. Demande au responsable de guilde de vérifier le catalogue du site."
  end
  panel.empty:SetText(#rows == 0 and emptyText or "")
  local unit = view == 2 and "artisan" or view == 4 and "demande" or "recette"
  panel.count:SetText(#rows .. " " .. unit .. (#rows > 1 and "s" or ""))
  page(panel, 7, rows, first, function(start) first = start render() end)
  for i, line in ipairs(panel.lines) do
    local row = rows[first + i - 1]
    if row then
      line:Show()
      line.icon:SetTexture(artwork(row.recipe))
      local grade = recipes and planGrade(row.recipe)
      line.title:SetText(grade and colored(grade[1], row.label) or row.label)
      line.value:SetText(row.right)
      if row.key == selected then line.mark:Show() else line.mark:Hide() end
      line:SetScript("OnClick", function()
        for _, other in ipairs(panel.lines) do other.mark:Hide() end
        line.mark:Show()
        selected, offset = row.key, 1
        detail()
      end)
      if row.recipe then tip(line, row.recipe.id) else line:SetScript("OnEnter", nil) end
    else line:Hide() end
  end
  detail()
end

selectView = function(index, profession, query)
  view, job, first, quick = index, profession, 1, false
  panel.search:SetText(query or "")
  panel.jobList:Hide()
  panel.sortList:Hide()
  render()
end

-- Éditeur : inventaire local, puis revue en lecture seule avant mise en file.
local function close()
  edit:Hide()
  edit.current, edit.accept = nil, nil
end

local function checkQuantity()
  local n = tonumber(edit.qty:GetText())
  if n and n >= 1 and n <= 200 and n == math.floor(n) then return n end
end

local function refreshAmounts()
  if not edit or not edit.current then return end
  local qty = checkQuantity()
  local parts = W.Components(edit.current.recipe, qty or 1)
  local problem = not qty and "Quantité attendue · 1 à 200." or nil
  local canRead = true
  for i, part in ipairs(parts) do
    local row = edit.lines[i]
    local n = tonumber(row.give:GetText()) or 0
    row.total:SetText(tostring(part.need))
    row.bags:SetText(amount(part))
    row.missing:SetText(part.missing and colored(part.missing > 0 and red or green, part.missing) or "?")
    row.rest:SetText(n <= part.need and tostring(part.need - n) or colored(red, "!"))
    if n > part.need or n < 0 or n ~= math.floor(n) then problem = "Quantité fournie supérieure au besoin ou invalide." end
    if part.bags == nil then canRead = false end
  end
  edit.presets.bags:SetEnabled(canRead and #parts > 0)
  for key, btn in pairs(edit.presets) do UI.PaintButton(btn, edit.preset == key and "active" or "normal") end
  edit.problem:SetText(problem and colored(red, problem) or (not canRead and "Sacs illisibles · saisie manuelle possible." or "Sacs uniquement · seul ton engagement est envoyé."))
  edit.next:SetEnabled(not problem and #parts <= 8)
  return not problem and #parts <= 8
end

local function preset(key)
  local amounts = W.Offer(edit.current.recipe, checkQuantity() or 1, key)
  if not amounts then return end
  edit.updating = true
  for i, part in ipairs(edit.current.recipe.reagents) do
    edit.lines[i].give:SetText(tostring(amounts[tostring(part.item_id)]))
  end
  edit.updating, edit.preset = false, key
  if #edit.current.recipe.reagents == 0 then edit.materials = key == "all" and "all" or "none" end
  refreshAmounts()
end

local function submit()
  local ok, err = edit.accept()
  if ok then close() selectView(4) else edit.problem:SetText(colored(red, text(err))) end
end

confirm = function(title, accept, localMessage)
  edit.current, edit.accept = nil, accept
  edit.next:Show()
  edit.form:Hide()
  edit.title:SetText(title)
  edit.review:SetText(localMessage or "Le site vérifiera les droits et l'état de la demande à la prochaine synchronisation.")
  edit.review:Show()
  edit.problem:SetText(localMessage and "" or "En attente du /reload ou de la déconnexion.")
  edit.next:SetEnabled(true)
  edit.next:SetText("Confirmer")
  edit.next:SetScript("OnClick", submit)
  edit.back:SetText("Annuler")
  edit.back:SetScript("OnClick", close)
  edit:Show()
end

local function review()
  if not refreshAmounts() then return end
  local e = edit.current
  local qty = checkQuantity()
  local op = { action = "create", recipe = e.recipe.id, qty = qty, note = edit.note:GetText() or "",
    target = edit.targets[edit.targetIndex].id, materials = edit.materials }
  local rows = { colored(gold, qty .. " × " .. text(e.recipe.name)), "Pour " .. text(ns.char.name)
    .. " · " .. text(edit.targets[edit.targetIndex].name), "", colored(gold, "Je fournis / requis") }
  if #e.recipe.reagents > 0 then
    op.supplied = {}
    local all, any = true, false
    for i, part in ipairs(W.Components(e.recipe, qty)) do
      local n = tonumber(edit.lines[i].give:GetText()) or 0
      all, any = all and n == part.need, any or n > 0
      op.supplied[tostring(part.id)] = n
      rows[#rows + 1] = n .. " / " .. part.need .. "  " .. text(part.name) .. colored(dim, "  · reste " .. (part.need - n))
    end
    op.materials = all and "all" or any and "partial" or "none"
  else rows[#rows + 1] = general[op.materials] end
  rows[#rows + 1] = "\n" .. text(op.note)
  edit.form:Hide()
  edit.review:SetText(table.concat(rows, "\n"))
  edit.review:Show()
  edit.accept = function() return W.Queue(op) end
  edit.next:SetText("Créer la demande")
  edit.next:SetScript("OnClick", submit)
  edit.back:SetText("Modifier")
  edit.back:SetScript("OnClick", function()
    edit.form:Show()
    edit.review:Hide()
    edit.next:SetText("Vérifier")
    edit.next:SetScript("OnClick", review)
    edit.back:SetText("Annuler")
    edit.back:SetScript("OnClick", close)
    refreshAmounts()
  end)
end

editor = function(e, componentsOnly)
  local recipe = e.recipe
  if #recipe.reagents > #edit.lines then
    panel.hint:SetText("Recette spéciale · voir le détail sur le site.")
    return
  end
  edit.current, edit.updating, edit.materials = e, true, "none"
  local enchanting = e.job.slug == "enchanting" and not recipe.product
  edit.title:SetText(componentsOnly and "Composants" or enchanting and "Demande d'enchantement" or "Demande de craft")
  edit.recipe:SetText(text(recipe.name))
  edit.qty:SetText("1")
  edit.targets = { { name = "Tous les artisans" } }
  for _, a in ipairs(e.people) do
    if a.char.owner ~= W.book.account then table.insert(edit.targets, a.char) end
  end
  edit.targetIndex = 1
  edit.target:SetText("Tous les artisans  >")
  edit.note:SetText("")
  edit.noteLabel:SetText(enchanting and "Lieu et disponibilités" or "Note de livraison")
  edit.review:Hide()
  edit.form:Show()
  edit.next:SetText("Vérifier")
  edit.next:SetScript("OnClick", review)
  edit.back:SetText(componentsOnly and "Fermer" or "Annuler")
  edit.back:SetScript("OnClick", close)
  if componentsOnly then edit.next:Hide() edit.note:Hide() edit.target:Hide() edit.noteLabel:Hide()
  else edit.next:Show() edit.note:Show() edit.target:Show() edit.noteLabel:Show() end
  edit.empty:SetText(#recipe.reagents == 0 and "Détail indisponible. Précise tes composants en note." or "")
  for i, row in ipairs(edit.lines) do
    local part = recipe.reagents[i]
    if part then
      row:Show()
      row.name:SetText(text(part.name))
      itemIcon(row.icon, part.item_id)
      tip(row, part.item_id, true)
    else row:Hide() end
  end
  edit.updating = false
  preset("none")
  edit:Show()
end

local function buildEditor()
  edit = CreateFrame("Frame", "WoWForeverGuildeCraft", UIParent, "BackdropTemplate")
  edit:SetFrameStrata("FULLSCREEN_DIALOG")
  edit:SetSize(564, 486)
  edit:SetPoint("CENTER")
  edit:EnableMouse(true)
  UI.Surface(edit, { .09,.14,.15 }, { .68,.53,.30 }, 2)
  tinsert(UISpecialFrames, "WoWForeverGuildeCraft")
  edit:Hide()
  edit.title = UI.Label(edit, "", 16, 12, 520, "GameFontNormalLarge")
  edit.review = UI.Label(edit, "", 18, 60, 526, "GameFontHighlight", nil, true)
  local f = CreateFrame("Frame", nil, edit)
  f:SetAllPoints()
  edit.form = f
  edit.recipe = UI.Label(f, "", 16, 44, 261, "GameFontNormal")
  UI.Label(f, "Quantité", 280, 46, 62)
  edit.qty = input(f, 344, 39, 42, 3, true)
  edit.qty:SetScript("OnTextChanged", function(_, user)
    if user and not edit.updating and edit.current then
      if edit.preset and checkQuantity() then preset(edit.preset) else refreshAmounts() end
    end
  end)
  edit.target = button(f, "", 390, 38, 158, function(self)
    edit.targetIndex = edit.targetIndex % #edit.targets + 1
    self:SetText(text(edit.targets[edit.targetIndex].name) .. "  >")
  end)
  UI.Rect(f, 14, 72, 536, 22, inset)
  for _, col in ipairs({ {"Objet",18,181},{"Requis",201,51},{"En sac",256,51},{"Manque",309,59},{"Je fournis",379,78},{"Reste",469,72} }) do
    UI.Label(f, col[1], col[2], 76, col[3], nil, col[2] == 18 and "LEFT" or "CENTER")
  end
  edit.empty = UI.Label(f, "", 18, 104, 510)
  edit.lines = {}
  for i = 1, 8 do
    local row = at(CreateFrame("Button", nil, f), 16, 94 + (i-1)*28)
    edit.lines[i] = row
    row:SetSize(532,28)
    row.icon = at(row:CreateTexture(nil,"ARTWORK"), 2, 4)
    row.icon:SetSize(20,20)
    row.name = UI.Label(row, "", 28, 7, 154)
    row.total = UI.Label(row, "", 185, 7, 51, nil, "CENTER")
    row.bags = UI.Label(row, "", 240, 7, 51, nil, "CENTER")
    row.missing = UI.Label(row, "", 293, 7, 59, nil, "CENTER")
    row.give = input(row, 376, 2, 56, 7, true)
    row.give:SetScript("OnTextChanged", function(_, user)
      if user and not edit.updating then edit.preset = nil refreshAmounts() end
    end)
    row.rest = UI.Label(row, "", 453, 7, 72, nil, "CENTER")
  end
  edit.presets = {}
  for i, option in ipairs({ {"all","Tout fournir"}, {"bags","Fournir ce que j'ai"}, {"none","Ne rien fournir"} }) do
    edit.presets[option[1]] = button(f, option[2], 16 + (i-1)*179, 323, 173, function() preset(option[1]) end)
  end
  edit.noteLabel = UI.Label(f, "", 16, 358, 390, "GameFontNormalSmall")
  edit.note = input(f, 21, 377, 518, 240)
  edit.problem = UI.Label(edit, "", 16, 410, 530)
  edit.back = button(edit, "Annuler", 251, 444, 130, close)
  edit.next = button(edit, "Vérifier", 388, 444, 160, review, "primary")
end

function W.Redraw(bags)
  if not panel then return end
  if bags then
    if edit:IsShown() and edit.form:IsShown() then
      if edit.preset == "bags" and checkQuantity() then preset("bags") end
      refreshAmounts()
    end
    if view == 1 or view == 3 then detail() end
  else
    W.Refresh()
    render(true)
  end
end

local function build(f)
  panel = f
  UI.Label(f, "Métiers de la guilde", 16, 8, 310, "GameFontNormalLarge")
  panel.scan = UI.Label(f, "", 328, 11, 356, nil, "RIGHT")
  f.tabs = {}
  for i, name in ipairs(pages) do
    f.tabs[i] = button(f, name, 16+(i-1)*168,36,162,function() selectView(i) end)
  end
  f.jobList = box(f,16,95,175,26)
  f.jobList:SetFrameStrata("FULLSCREEN")
  f.jobList:Hide()
  f.job = dropdown(f,16,175,function()
    f.sortList:Hide()
    if f.jobList:IsShown() then f.jobList:Hide() else f.jobList:Show() end
  end)
  button(f.jobList,"Tous les métiers",0,0,175,function() selectView(view) end)
  local count = 1
  for _, def in ipairs(W.book and W.book.jobs or {}) do
    local p = W.jobs[def.id]
    if p and (p.people > 0 or p.total > 0) then
      button(f.jobList, text(p.name), 0,count*24,175,function() selectView(view,p.id) end, "quiet")
      count = count+1
    end
  end
  f.jobList:SetHeight(count*24)
  f.sortList = box(f,395,96,155,78)
  f.sortList:SetFrameStrata("FULLSCREEN")
  f.sortList:Hide()
  f.sort = dropdown(f,395,155,function()
    f.jobList:Hide()
    if f.sortList:IsShown() then f.sortList:Hide() else f.sortList:Show() end
  end)
  f.sortOptions = {}
  for i, key in ipairs({ "name", "rare", "common" }) do
    f.sortOptions[key] = button(f.sortList, sortNames[key], 0, (i-1)*26, 155, function()
      f.sortList:Hide()
      ns.db.settings.recipeSort = key
      first = 1
      render()
    end, "quiet")
  end
  f.search = input(f,207,71,343,72,false)
  f.placeholder = UI.Label(f,"",212,76,330)
  f.search:SetScript("OnTextChanged", function(self,user)
    if (self:GetText() or "") == "" then f.placeholder:Show() else f.placeholder:Hide() end
    if user then
      ns.Debounce("workshop.search",.15,function()
        if UI.Shown("workshop") then first = 1 render() end
      end)
    end
  end)
  f.quick = button(f,"En ligne",563,70,121,function()
    quick, first = not quick, 1
    render()
  end)
  UI.Rect(f,16,104,340,23,inset)
  f.col1 = UI.Label(f,"",24,109,207)
  f.col2 = UI.Label(f,"",227,109,120,nil,"RIGHT")
  f.empty = UI.Label(f,"",24,142,310,nil,nil,true)
  f.lines = {}
  for i=1,7 do
    local line = at(CreateFrame("Button",nil,f),16,127+(i-1)*30)
    f.lines[i] = line
    line:SetSize(340,30)
    if i%2==0 then UI.Rect(line,0,0,340,30,{1,1,1,.028}) end
    line.mark = UI.Rect(line,0,0,340,30,{.23,.19,.12},"BORDER")
    line:SetHighlightTexture("Interface\\QuestFrame\\UI-QuestTitleHighlight","ADD")
    line.icon = at(line:CreateTexture(nil,"ARTWORK"),6,4)
    line.icon:SetSize(22,22)
    line.title = UI.Label(line,"",36,8,195)
    line.value = UI.Label(line,"",231,8,101,nil,"RIGHT")
    UI.Rect(line,0,29,340,1,{1,1,1,.08})
  end
  f.count = UI.Label(f,"",20,346,190)
  pageButtons(f,249,338)
  local d = box(f,366,104,318,252)
  f.info = d
  d.image = at(d:CreateTexture(nil,"ARTWORK"),10,10)
  d.image:SetSize(35,35)
  d.title = UI.Label(d,"",55,11,253,"GameFontNormal")
  d.sub = UI.Label(d,"",55,31,253)
  d.body = UI.Label(d,"",11,56,294,nil,nil,true)
  d.note = button(d,"Lire la note",11,78,145)
  d.link = button(d,"Chuchoter",206,78,104)
  d.caption = UI.Label(d,"",11,111,295,"GameFontNormalSmall")
  d.lines = {}
  for i=1,3 do
    local line = at(CreateFrame("Button", nil, d),10,129+(i-1)*31)
    d.lines[i] = line
    line:SetSize(298,31)
    UI.Rect(line,0,0,298,1,{1,1,1,.08})
    line.name = UI.Label(line,"",0,9,184)
    line.value = UI.Label(line,"",181,9,117,nil,"RIGHT")
    line.click = button(line,"",190,3,108)
  end
  pageButtons(d,201,222)
  d.openRecipe = button(d,"Voir la recette",11,222,145)
  d.grade = UI.Label(d,"",11,229,182)
  UI.Rect(f,3,368,694,45,inset)
  f.hint = UI.Label(f,"",16,383,309)
  f.other = button(f,"",327,377,148)
  f.main = button(f,"",483,377,201)
  buildEditor()
  f:SetScript("OnHide",function() close() f.jobList:Hide() f.sortList:Hide() end)
end

UI.AddTab({
  key = "workshop", order = 1.5, label = "Métiers", name = "WoWForeverGuildeWorkshop", build = build,
  show = function()
    local roster = C_GuildInfo and C_GuildInfo.GuildRoster or GuildRoster
    if roster then pcall(roster) end
    W.Refresh()
    if not selected and not job and view == 1 then
      for id, def in pairs(W.jobs) do if def.slug == "enchanting" and def.total > 0 then job = id end end
    end
    render(true)
  end,
})
