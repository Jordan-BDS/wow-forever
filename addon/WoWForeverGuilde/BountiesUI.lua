-- Primes manuelles. Liste et formulaire escamotable, également accessible depuis Wanted.
-- L'annulation utilise un bouton dédié et la confirmation de l'addon.
-- Clic droit sur la cible ou le focus : « Prime » ouvre une fiche individuelle indépendante.
-- « Prime sur la guilde … » conserve l'onglet. L'entrée passe par le menu du jeu
-- (`Menu.ModifyMenu`), ou par l'ancien (`UnitPopup_ShowMenu`) si le client n'a que celui-là.
local ADDON, ns = ...

local BountiesUI = {}
ns.BountiesUI = BountiesUI
local L = ns.L

local UI = ns.UI
local COLUMNS = {
  { L.BOUNTY_COL_TARGET, 6, 157 }, { L.BOUNTY_COL_REWARD, 171, 184 }, { L.BOUNTY_COL_BY, 361, 105 },
  { L.BOUNTY_COL_SEEN, 474, 78, "RIGHT" },
}
local frame, card
local rows = {}
local pending = false

local function trim(s)
  return (tostring(s or ""):gsub("^%s+", ""):gsub("%s+$", ""))
end

local function cells(entry)
  local seen = ""
  if entry.seen and entry.seen.t then seen = "|cffbcbcbc" .. ns.UI.Ago(entry.seen.t) .. "|r" end
  local target = entry.kind == "g" and ns.Bounties.Label(entry) or ns.ClassColored(entry.name, entry.class)
  return {
    L.ICON_COIN .. " " .. target,
    "|cffffd100" .. ns.Bounties.Reward(entry) .. "|r",
    ns.ClassColored(entry.by or "?", entry.byClass),
    seen,
  }
end

--- Lignes à afficher : { entry, cells }, les primes les plus fortes d'abord. Exposé pour les tests.
function BountiesUI.Lines()
  local lines = {}
  for _, entry in ipairs(ns.Bounties.Sorted()) do lines[#lines + 1] = { entry = entry, cells = cells(entry) } end
  return lines
end

--- Le bouton d'annulation n'existe que pour mes propres primes en jeu.
local function askCancel(entry)
  if not (entry and ns.Bounties.Open(entry) and ns.Bounties.IsMine(entry) and entry.guid) then return end
  ns.UI.Dialogs.WFG_BOUNTY_CANCEL = ns.UI.Dialogs.WFG_BOUNTY_CANCEL or {
    button1 = L.BOUNTY_CANCEL_YES,
    button2 = L.BOUNTY_CANCEL_NO,
    OnAccept = function(_, data)
      local ok, message = ns.Bounties.CancelEntry(data.entry)
      if ok then
        frame.status:SetText(message)
        frame.status:SetTextColor(1, .82, .48)
        BountiesUI.Render()
      end
    end,
  }
  ns.UI.ShowDialog("WFG_BOUNTY_CANCEL", string.format(L.BOUNTY_CANCEL_ASK, ns.Bounties.Label(entry)), { entry = entry })
end

local function row(i)
  local r = rows[i]
  if not r then
    r = ns.UI.MakeRow(frame.content, COLUMNS, i)
    r.noteIcon = UI.Icon(r, "chat", 450, 8, 14)
    r.cancel = UI.MakeButton(r, L.BOUNTY_CANCEL, 84, "danger")
    r.cancel:SetPoint("RIGHT", -4, 0)
    r.cancel:SetScript("OnClick", function() askCancel(r.entry) end)
    r.site = UI.Label(r, L.BOUNTY_MINE_SITE, 558, 9, 86, nil, "RIGHT")
    r:SetScript("OnEnter", function(self)
      if not (self.entry and GameTooltip) then return end
      ns.MapUI.ShowBountyTooltip(self.entry, self)
      if ns.Bounties.IsMine(self.entry) and not self.entry.guid then
        GameTooltip:AddLine(string.format(L.BOUNTY_CANCEL_SITE, ns.Bounties.Label(self.entry)), 1, .8, .5, true)
        GameTooltip:Show()
      end
    end)
    r:SetScript("OnLeave", function() if GameTooltip then GameTooltip:Hide() end end)
    rows[i] = r
  end
  return r
end

function BountiesUI.Render()
  if not frame or not ns.UI.Shown("bounties") then return end
  local lines = BountiesUI.Lines()
  for i, l in ipairs(lines) do
    local r = row(i)
    ns.UI.FillRow(r, l)
    r.entry = l.entry
    local mine = ns.Bounties.IsMine(l.entry)
    if UI.HasArt and l.entry.note then
      r.noteIcon:Show()
      r.cells[3]:SetWidth(84)
    else
      r.noteIcon:Hide()
      r.cells[3]:SetWidth(COLUMNS[3][3])
    end
    if mine and l.entry.guid then r.cancel:Show() else r.cancel:Hide() end
    if mine and not l.entry.guid then r.site:Show() else r.site:Hide() end
    r:Show()
  end
  for i = #lines + 1, #rows do
    rows[i]:Hide()
    rows[i].entry = nil
  end
  frame.content:SetSize(ns.UI.LIST_WIDTH, math.max(#lines, 1) * ns.UI.ROW_HEIGHT)
  if #lines == 0 then frame.empty:Show() else frame.empty:Hide() end
end

--- Rafraîchissement regroupé (Bounties.lua l'appelle à chaque prime posée, annulée, vue ou payée d'un kill).
function BountiesUI.Refresh()
  if pending or not (ns.UI.Shown("bounties") or (card and card:IsShown())) then return end
  pending = true
  C_Timer.After(ns.Data.ROSTER_REFRESH, function()
    pending = false
    ns.Safe("bounties.render", BountiesUI.Render)
    if card and card:IsShown() then ns.Safe("bounties.player", BountiesUI.RefreshPlayer) end
  end)
end

local function say(text, bad)
  frame.status:SetText(text or "")
  frame.status:SetTextColor(bad and 1 or 0.6, bad and 0.4 or 0.9, bad and 0.4 or 0.6)
end

local function isGuild()
  return frame.guild:GetChecked() and true or false
end

--- « Ma cible » : le nom du joueur adverse ciblé, ou de sa guilde si la case est cochée.
local function fromTarget()
  local name, why = ns.Bounties.TargetName(isGuild())
  if not name then return say(why, true) end
  frame.name:SetText(name)
  say("")
end

local function preview()
  local gold = tonumber(frame.gold:GetText())
  local count = trim(frame.kills:GetText())
  local max = count == "" and 1 or tonumber(count)
  local ok = gold and gold >= 1 and gold <= ns.Data.BOUNTY_MAX_GOLD
    and max and max >= 1 and max <= ns.Data.BOUNTY_MAX_KILLS
  frame.total:SetText(ok and string.format(L.BOUNTY_TOTAL, gold, max, gold * max) or "")
end

local function toggleEditor(open)
  frame.editing = open
  if open then frame.editor:Show() else frame.editor:Hide() end
  if open or not UI.HasArt then frame.plus:Hide() else frame.plus:Show() end
  frame.edit:SetText(open and L.BOUNTY_CLOSE or L.BOUNTY_FORM_POST)
  local top = open and 223 or 86
  frame.bar:SetPoint("TOPLEFT", 16, -(top - 23))
  frame.scroll:SetPoint("TOPLEFT", 16, -top)
  frame.empty:SetPoint("TOPLEFT", 22, -top - 8)
  frame.status:SetPoint("TOPLEFT", 16, open and -178 or -40)
end

-- La fenêtre de confirmation peut attendre derrière une autre question. Le brouillon
-- reste intact jusqu'à la création effective, y compris quand on choisit « Modifier ».
local function done(entry, message)
  frame.pending = false
  for _, control in ipairs(frame.inputs) do control:SetEnabled(true) end
  if entry then
    frame.name:SetText("")
    frame.gold:SetText("")
    frame.kills:SetText("1")
    toggleEditor(false)
    BountiesUI.Render()
  end
  say(message, not entry)
  preview()
end

local function submit()
  if frame.pending then return end
  local name = trim(frame.name:GetText())
  if name == "" then return say(L.BOUNTY_FORM_NO_NAME, true) end
  local gold, max = tonumber(trim(frame.gold:GetText())), tonumber(trim(frame.kills:GetText()))
  if trim(frame.kills:GetText()) == "" then max = 1 end
  local asked, why = ns.Bounties.Ask(name, gold, max or 0, isGuild() and "g" or nil, done)
  if not asked then return say(why, true) end
  frame.pending = true
  for _, control in ipairs(frame.inputs) do control:SetEnabled(false) end
  frame.name:ClearFocus()
  frame.gold:ClearFocus()
  frame.kills:ClearFocus()
  say(L.BOUNTY_FORM_ASKED)
end

local function input(parent, x, y, width, numeric, letters)
  local box = CreateFrame("EditBox", nil, parent, "InputBoxTemplate")
  box:SetSize(width, 20)
  box:SetPoint("TOPLEFT", x, y)
  box:SetAutoFocus(false)
  box:SetMaxLetters(letters)
  if numeric then box:SetNumeric(true) end
  box:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
  box:SetScript("OnEnterPressed", function(self)
    self:ClearFocus()
    ns.Safe("bounties.form", submit)
  end)
  return box
end

local function build(panel)
  frame = panel
  UI.Label(frame, L.BOUNTY_OPEN, 16, 10, 394, "GameFontNormalLarge")
  frame.edit = UI.MakeButton(panel, L.BOUNTY_FORM_POST, 188, "primary")
  frame.edit:SetPoint("TOPRIGHT", -16, -7)
  frame.plus = UI.Icon(frame.edit, "plus", 10, 5, 16)
  frame.edit:SetScript("OnClick", function()
    toggleEditor(not frame.editing)
    if frame.editing then frame.name:SetFocus() end
  end)
  frame.status = UI.Label(panel, "", 16, 40, 660)
  frame.editor = CreateFrame("Frame", nil, frame, "BackdropTemplate")
  local editor = frame.editor
  editor:SetSize(666, 130)
  editor:SetPoint("TOPLEFT", 16, -42)
  UI.Surface(editor, { .05, .08, .09 })
  frame.nameLabel = UI.Label(editor, L.BOUNTY_FORM_NAME, 12, 10, 220, "GameFontNormalSmall")
  frame.name = input(editor, 18, -30, 230, false, 64)
  frame.target = UI.MakeButton(editor, L.BOUNTY_FORM_TARGET, 96)
  frame.target:SetPoint("TOPLEFT", 264, -27)
  frame.target:SetScript("OnClick", function() ns.Safe("bounties.form", fromTarget) end)
  UI.Label(editor, L.BOUNTY_FORM_GOLD, 390, 10, 100, "GameFontNormalSmall")
  frame.gold = input(editor, 396, -30, 84, true, 6)
  UI.Label(editor, L.BOUNTY_FORM_KILLS, 506, 10, 154, "GameFontNormalSmall")
  frame.kills = input(editor, 512, -30, 84, true, 3)
  frame.kills:SetText("1")
  frame.name:SetScript("OnTabPressed", function() frame.gold:SetFocus() end)
  frame.gold:SetScript("OnTabPressed", function() frame.kills:SetFocus() end)
  frame.kills:SetScript("OnTabPressed", function() frame.name:SetFocus() end)
  frame.guild = UI.MakeCheck(editor, L.BOUNTY_FORM_GUILD, isGuild, function(on)
    frame.nameLabel:SetText(on and L.BOUNTY_FORM_GUILD_NAME or L.BOUNTY_FORM_NAME)
    frame.name:SetText("")
    say("")
  end)
  frame.guild:SetPoint("TOPLEFT", 9, -61)
  frame.total = UI.Label(editor, "", 14, 98, 470, "GameFontNormal")
  frame.gold:SetScript("OnTextChanged", preview)
  frame.kills:SetScript("OnTextChanged", preview)
  frame.post = UI.MakeButton(editor, L.BOUNTY_REVIEW, 140, "primary")
  frame.post:SetPoint("BOTTOMRIGHT", -12, 10)
  frame.inputs = { frame.post, frame.edit, frame.guild, frame.name, frame.target, frame.gold, frame.kills }
  frame.post:SetScript("OnClick", function() ns.Safe("bounties.form", submit) end)
  UI.MakeColumnHeaders(frame, COLUMNS, -63)
  UI.ScrollList(frame, 86, 55)
  frame.empty = UI.Label(frame, L.BOUNTY_TAB_EMPTY, 22, 94, 626)
  UI.Label(frame, L.BOUNTY_INFO, 16, 373, 655, nil, nil, true)
  toggleEditor(false)
end

UI.AddTab({
  key = "bounties", order = 2.5, label = L.BOUNTY_TAB, name = "WoWForeverGuildeBounties", build = build,
  show = BountiesUI.Render, refresh = BountiesUI.Render,
})

function BountiesUI.Frame() return frame end -- tests

--- Ouvre l'onglet, le formulaire rempli : ce nom (de joueur, ou de guilde si `guild`), un kill, l'or à saisir.
function BountiesUI.Prefill(name, guild)
  ns.UI.Open("bounties")
  if not frame then return end
  if frame.pending then return say(L.BOUNTY_PENDING, true) end
  toggleEditor(true)
  frame.guild:SetChecked(guild and true or false)
  frame.nameLabel:SetText(guild and L.BOUNTY_FORM_GUILD_NAME or L.BOUNTY_FORM_NAME)
  frame.name:SetText(name or "")
  frame.gold:SetText("")
  frame.kills:SetText("1")
  preview()
  say(L.BOUNTY_FORM_PREFILLED)
  frame.gold:SetFocus()
end

-- --- Fiche individuelle, indépendante de /mf --------------------------------------------------
local Bounties = ns.Bounties

-- Chaque champ peut devenir illisible séparément en combat.
local function read(fn, ...)
  if not fn then return nil end
  local ok, value, second = pcall(fn, ...)
  if ok then return ns.plain(value), ns.plain(second) end
end

local function stringValue(value)
  return type(value) == "string" and value ~= "" and value or nil
end

local function menuTarget(unit)
  if type(unit) ~= "string" or read(UnitIsPlayer, unit) ~= true or read(UnitCanAttack, "player", unit) ~= true then
    return nil
  end
  local name = ns.UnitDisplayName(unit)
  if not name then return nil end
  local className, class = read(UnitClass, unit)
  local level = read(UnitLevel, unit)
  return {
    unit = unit, name = name, guid = stringValue(read(UnitGUID, unit)), guild = ns.UnitGuild(unit),
    race = stringValue(read(UnitRace, unit)), class = stringValue(class), className = stringValue(className),
    level = type(level) == "number" and level > 0 and level or nil,
    zone = stringValue(read(GetZoneText)), sub = stringValue(read(GetSubZoneText)),
  }
end

local function samePlayer(a, b)
  if not a or not b then return false end
  if a.guid and b.guid then return a.guid == b.guid end
  return a.name == b.name
end

local function portrait(f, target)
  local image = f.portrait
  image:SetTexture(nil)
  image:SetTexCoord(0, 1, 0, 1)
  -- Un menu peut rester ouvert quand « target » désigne déjà quelqu'un d'autre.
  local unit = target.unit
  local matches = target.guid and target.guid == read(UnitGUID, unit)
    or (not target.guid and target.name == ns.UnitDisplayName(unit))
  if matches and SetPortraitTexture then
    local ok, drawn = pcall(SetPortraitTexture, image, unit)
    if ok and drawn ~= false then return end
  end
  local coords = target.class and CLASS_ICON_TCOORDS and CLASS_ICON_TCOORDS[target.class]
  if coords then
    image:SetTexture("Interface\\Glues\\CharacterCreate\\UI-CharacterCreate-Classes")
    image:SetTexCoord(unpack(coords))
  else
    image:SetTexture("Interface\\Icons\\INV_Misc_QuestionMark")
  end
end

local function identity(f, target)
  portrait(f, target)
  f.name:SetText(ns.ClassColored(target.name, target.class))
  f.level:SetText(target.level and tostring(target.level) or "")
  if target.level then f.badge:Show() else f.badge:Hide() end
  local details = {}
  if target.race then details[#details + 1] = target.race end
  local class = target.className
  if not class or class == target.class then class = ns.ClassLabel(target.class) end
  if class ~= "" then details[#details + 1] = class end
  local y = 85
  local function line(label, text)
    label:SetText(text or "")
    if text and text ~= "" then
      label:SetPoint("TOPLEFT", 124, -y)
      y = y + 21
    end
  end
  line(f.race, table.concat(details, " · "))
  line(f.guild, target.guild and "<" .. target.guild .. ">")
  line(f.place, ns.Positions.Where(target))
end

local function clearFocus(f)
  f.gold:ClearFocus()
  f.kills:ClearFocus()
  f.note:ClearFocus()
end

local function showTotal(f, gold, count)
  local valid = gold and count and gold >= 1 and gold <= ns.Data.BOUNTY_MAX_GOLD
    and count >= 1 and count <= ns.Data.BOUNTY_MAX_KILLS and gold % 1 == 0 and count % 1 == 0
  f.math:SetText(valid and string.format(L.BOUNTY_TARGET_MATH, gold, count, count > 1 and "s" or "") or "")
  f.total:SetText(valid and L.ICON_COIN .. " " .. string.format(L.BOUNTY_TARGET_AMOUNT, gold * count) or "—")
  return valid
end

local function updateFields()
  local f = card
  if not f or f.mode ~= "edit" then return end
  local gold, count = tonumber(f.gold:GetText()), tonumber(f.kills:GetText())
  local limit = Bounties.NoteLength(f.note:GetText() or "")
  f.counter:SetText(string.format("%d / 200", limit))
  local valid = showTotal(f, gold, count)
  f.less:SetEnabled(count ~= nil and count > 1)
  f.more:SetEnabled(not count or count < ns.Data.BOUNTY_MAX_KILLS)
  for amount, button in pairs(f.values) do UI.PaintButton(button, gold == amount and "active" or "quiet") end
  f.action:SetEnabled(valid and limit <= 200 or false)
  local problem
  if limit > 200 then problem = L.BOUNTY_NOTE_LONG
  elseif not valid and f.gold:GetText() ~= "" then
    problem = string.format(L.BOUNTY_BAD_AMOUNT, ns.Data.BOUNTY_MAX_GOLD, ns.Data.BOUNTY_MAX_KILLS)
  end
  f.problem:SetText(problem or "")
end

-- Les autres contrats sont informatifs. Seul le mien empêche une nouvelle pose.
local function contracts(f)
  local own, others = Bounties.PlayerContracts(f.target.name)
  f.others = others
  local offset = #others > 0 and 26 or 0
  if #others > 0 then
    local first = others[1]
    local text = #others > 1 and string.format(L.BOUNTY_TARGET_MANY, #others)
      or string.format(L.BOUNTY_TARGET_OTHERS, first.by or "?", Bounties.Reward(first))
    f.otherText:SetText(L.ICON_COIN .. "  " .. text)
    f.other:Show()
  else f.other:Hide() end
  f:SetSize(478, 536 + offset)
  f.editor:SetPoint("TOPLEFT", 20, -177 - offset)
  f.summary:SetPoint("TOPLEFT", 20, -177 - offset)
  return own
end

local function editCard(f)
  f.mode, f.order = "edit", nil
  f.title:SetText(L.BOUNTY_TARGET_TITLE)
  f.summary:Hide()
  f.editor:Show()
  f.back:SetText(L.BOUNTY_TARGET_CLOSE)
  f.action:SetText(L.BOUNTY_TARGET_VERIFY)
  updateFields()
  f.gold:SetFocus()
  f.gold:HighlightText()
end

local function displayOrder(f, mode, order, message)
  clearFocus(f)
  f.mode, f.order = mode, order
  f.editor:Hide()
  f.summary:Show()
  local review = mode == "review"
  f.title:SetText(review and L.BOUNTY_TARGET_CHECK or mode == "mine" and L.BOUNTY_TARGET_MINE or L.BOUNTY_TARGET_DONE)
  f.back:SetText(review and L.BOUNTY_EDIT or L.BOUNTY_TARGET_CLOSE)
  f.action:SetText(review and L.BOUNTY_CONFIRM_YES or L.BOUNTY_TARGET_VIEW)
  f.action:SetEnabled(true)
  showTotal(f, order.gold, order.max)
  f.terms:SetText(review and string.format(L.BOUNTY_TARGET_TERMS, order.gold, order.max,
    order.max == 1 and "" or "s") or Bounties.Reward(order))
  if order.item and order.item ~= "" then
    f.math:SetText("")
    f.total:SetText(Bounties.Reward(order))
  end
  local note = Bounties.NoteText(order.note)
  f.noteTitle:SetText(note and L.BOUNTY_TARGET_NOTE or "")
  f.quote:SetText(note and "« " .. note .. " »" or "")
  f.info:SetText(message or L.BOUNTY_TARGET_PAY)
end

function BountiesUI.RefreshPlayer()
  local f = card
  if f.mode == "done" then return end
  local own = contracts(f)
  if own then
    displayOrder(f, "mine", own)
  elseif f.mode == "mine" then
    editCard(f)
  end
end

local function cardAction()
  local f = card
  if not f or f.busy or not f:IsShown() then return end
  if f.mode == "mine" or f.mode == "done" then
    f:Hide()
    UI.Open("bounties")
    return
  end
  local own = contracts(f)
  if own then return displayOrder(f, "mine", own) end
  if f.mode == "edit" then
    local order, why = Bounties.Prepare(f.target.name, tonumber(f.gold:GetText()),
      tonumber(f.kills:GetText()) or 0, nil, f.note:GetText())
    if not order then f.problem:SetText(why) return end
    displayOrder(f, "review", order)
  elseif f.mode == "review" then
    f.busy = true
    local entry, message = Bounties.Confirm(f.order)
    f.busy = nil
    if not entry then
      editCard(f)
      f.problem:SetText(message)
      return
    end
    entry.class = f.target.class
    displayOrder(f, "done", entry, message)
    f.gold:SetText("")
    f.kills:SetText("1")
    f.note:SetText("")
  end
end

local function buildIdentity(f)
  UI.Rect(f, 3, 3, 472, 40, { .13, .20, .21 }, "ARTWORK")
  UI.Icon(f, "swords", 17, 14, 18)
  f.title = UI.Label(f, "", 44, 14, 372, "GameFontNormalLarge")
  local close = CreateFrame("Button", nil, f, "UIPanelCloseButton")
  close:SetPoint("TOPRIGHT", -5, -6)
  close:SetScript("OnClick", function() f:Hide() end)
  UI.Rect(f, 3, 43, 472, 119, { .06, .13, .15 }, "ARTWORK")
  if UI.HasArt then
    local landscape = f:CreateTexture(nil, "ARTWORK", nil, 1)
    landscape:SetTexture(UI.ArtPath)
    landscape:SetSize(472, 117)
    landscape:SetPoint("TOPLEFT", 3, -44)
    landscape:SetTexCoord(111 / 1024, 368 / 1024, 0, 1)
    landscape:SetVertexColor(.64, .7, .7)
  end
  -- Les deux textures partagent le même détourage rond sur les clients qui le proposent.
  local rim = f:CreateTexture(nil, "ARTWORK", nil, 2)
  rim:SetPoint("TOPLEFT", 19, -57)
  rim:SetSize(90, 90)
  if SetPortraitToTexture then
    pcall(SetPortraitToTexture, rim, "Interface\\Buttons\\WHITE8X8")
    rim:SetVertexColor(.79, .61, .34)
  end
  f.portrait = f:CreateTexture(nil, "ARTWORK", nil, 3)
  f.portrait:SetSize(84, 84)
  f.portrait:SetPoint("CENTER", rim, "CENTER")
  f.badge = CreateFrame("Frame", nil, f, "BackdropTemplate")
  f.badge:SetSize(28, 24)
  f.badge:SetPoint("BOTTOMRIGHT", rim, "BOTTOMRIGHT", 1, -1)
  UI.Surface(f.badge, { .06, .1, .11 }, { .76, .59, .32 }, 2)
  f.level = UI.Label(f.badge, "", 0, 5, 28, "GameFontNormal", "CENTER")
  f.name = UI.Label(f, "", 124, 57, 333, "GameFontNormalLarge")
  f.race = UI.Label(f, "", 124, 86, 332, "GameFontHighlight")
  f.guild = UI.Label(f, "", 124, 107, 332, "GameFontHighlight")
  f.guild:SetTextColor(.57, .87, .75)
  f.place = UI.Label(f, "", 124, 128, 332)
  f.other = CreateFrame("Frame", nil, f)
  f.other:SetSize(472, 26)
  f.other:SetPoint("TOPLEFT", 3, -162)
  f.other:EnableMouse(true)
  f.otherText = UI.Label(f.other, "", 16, 7, 438)
  f.other:SetScript("OnEnter", function(self)
    if not GameTooltip then return end
    GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
    GameTooltip:ClearLines()
    for _, entry in ipairs(f.others) do
      GameTooltip:AddDoubleLine(entry.by or "?", Bounties.Reward(entry))
      local note = Bounties.NoteText(entry.note)
      if note then GameTooltip:AddLine(note, 1, .88, .63, true) end
    end
    GameTooltip:Show()
  end)
  f.other:SetScript("OnLeave", function() if GameTooltip then GameTooltip:Hide() end end)
end

local function buildEditor(f)
  local e = CreateFrame("Frame", nil, f)
  f.editor = e
  e:SetSize(438, 232)
  UI.Label(e, L.BOUNTY_FORM_GOLD, 0, 0, 214, "GameFontNormal")
  UI.Label(e, L.BOUNTY_TARGET_KILLS, 254, 0, 184, "GameFontNormal")
  local function field(x, y, width, height)
    local box = CreateFrame("Frame", nil, e, "BackdropTemplate")
    box:SetPoint("TOPLEFT", x, -y)
    box:SetSize(width, height)
    UI.Surface(box, { .045, .09, .105 }, { .32, .4, .4 })
    return box
  end
  local function numeric(parent, width, length)
    local box = CreateFrame("EditBox", nil, parent)
    box:SetFontObject("GameFontHighlight")
    box:SetPoint("LEFT", 8, 0)
    box:SetSize(width, 30)
    box:SetNumeric(true)
    box:SetMaxLetters(length)
    box:SetAutoFocus(false)
    box:SetScript("OnTextChanged", updateFields)
    box:SetScript("OnEnterPressed", function() if f.mode == "edit" then cardAction() end end)
    box:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
    return box
  end
  local money = field(0, 22, 226, 33)
  f.gold = numeric(money, 169, 6)
  UI.Label(money, "po " .. L.ICON_COIN, 175, 9, 42, "GameFontNormal", "RIGHT")
  f.kills = numeric(field(296, 22, 100, 33), 84, 3)
  f.kills:SetJustifyH("CENTER")
  local function step(x, delta)
    local button = UI.MakeButton(e, delta > 0 and "+" or "-", 36)
    button:SetSize(36, 33)
    button:SetPoint("TOPLEFT", x, -22)
    button:SetScript("OnClick", function()
      local n = (tonumber(f.kills:GetText()) or 0) + delta
      f.kills:SetText(tostring(math.min(ns.Data.BOUNTY_MAX_KILLS, math.max(1, n))))
      updateFields()
    end)
    return button
  end
  f.less, f.more = step(254, -1), step(402, 1)
  UI.Label(e, string.format(L.BOUNTY_TARGET_LIMIT, ns.Data.BOUNTY_MAX_KILLS), 254, 69, 184, nil, "CENTER")
  f.values = {}
  for i, amount in ipairs({ 10, 25, 50, 100 }) do
    local button = UI.MakeButton(e, tostring(amount), 52, "quiet")
    button:SetPoint("TOPLEFT", (i - 1) * 58, -62)
    button:SetScript("OnClick", function()
      f.gold:SetText(tostring(amount))
      updateFields()
    end)
    f.values[amount] = button
  end
  UI.Label(e, L.BOUNTY_TARGET_NOTE .. " |cffb4c5c3· " .. L.BOUNTY_NOTE_OPTIONAL .. "|r", 0, 105, 343, "GameFontNormal")
  f.counter = UI.Label(e, "", 344, 107, 94, nil, "RIGHT")
  local inset = field(0, 128, 438, 80)
  local scroll = CreateFrame("ScrollFrame", nil, inset)
  scroll:SetPoint("TOPLEFT", 9, -7)
  scroll:SetSize(420, 66)
  f.note = CreateFrame("EditBox", nil, scroll)
  f.note:SetMultiLine(true)
  f.note:SetAutoFocus(false)
  f.note:SetSize(420, 66)
  f.note:SetMaxLetters(200)
  f.note:SetFontObject("GameFontHighlight")
  scroll:SetScrollChild(f.note)
  f.note:SetScript("OnCursorChanged", function(_, _, y, _, h)
    local top = math.abs(y)
    local current = scroll:GetVerticalScroll()
    if top < current then scroll:SetVerticalScroll(top)
    elseif top + h > current + 66 then scroll:SetVerticalScroll(top + h - 66) end
  end)
  f.note:SetScript("OnTextChanged", updateFields)
  f.note:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
  f.note:SetScript("OnEnterPressed", function(self) self:ClearFocus() end)
  f.gold:SetScript("OnTabPressed", function() f.kills:SetFocus() f.kills:HighlightText() end)
  f.kills:SetScript("OnTabPressed", function() f.note:SetFocus() end)
  f.note:SetScript("OnTabPressed", function() f.gold:SetFocus() end)
  f.problem = UI.Label(e, "", 0, 214, 438)
  f.problem:SetTextColor(1, .65, .52)
end

local function buildCard()
  local f = CreateFrame("Frame", "WoWForeverGuildePlayerBounty", UIParent, "BackdropTemplate")
  f:Hide()
  f:SetPoint("CENTER")
  f:SetFrameStrata("DIALOG")
  f:SetClampedToScreen(true)
  f:SetMovable(true)
  f:EnableMouse(true)
  f:RegisterForDrag("LeftButton")
  f:SetScript("OnDragStart", f.StartMoving)
  f:SetScript("OnDragStop", f.StopMovingOrSizing)
  f:SetScript("OnHide", clearFocus)
  tinsert(UISpecialFrames, "WoWForeverGuildePlayerBounty")
  UI.Surface(f, { .085, .15, .16 }, { .65, .50, .29 }, 2)
  buildIdentity(f)
  buildEditor(f)
  local summary = CreateFrame("Frame", nil, f)
  f.summary = summary
  summary:SetSize(438, 232)
  UI.Label(summary, L.BOUNTY_TARGET_REWARD, 0, 0, 438, "GameFontNormal")
  f.terms = UI.Label(summary, "", 0, 22, 438, "GameFontHighlight", nil, true)
  f.noteTitle = UI.Label(summary, "", 0, 64, 438, "GameFontNormal")
  f.quote = UI.Label(summary, "", 0, 86, 438, "GameFontHighlight", nil, true)
  f.info = UI.Label(summary, "", 0, 183, 438, nil, nil, true)
  local footer = CreateFrame("Frame", nil, f)
  footer:SetPoint("BOTTOMLEFT", 3, 3)
  footer:SetSize(472, 119)
  UI.Rect(footer, 0, 0, 472, 61, { .06, .12, .13 })
  UI.Label(footer, L.BOUNTY_TARGET_MAX, 17, 13, 214, "GameFontHighlight")
  f.math = UI.Label(footer, "", 17, 33, 215)
  f.total = UI.Label(footer, "", 223, 20, 232, "GameFontNormalLarge", "RIGHT")
  f.back = UI.MakeButton(footer, "", 108)
  f.back:SetSize(108, 32)
  f.back:SetPoint("BOTTOMRIGHT", -184, 12)
  f.back:SetScript("OnClick", function()
    if f.mode == "review" then editCard(f) else f:Hide() end
  end)
  f.action = UI.MakeButton(footer, "", 156, "primary")
  f.action:SetSize(156, 32)
  f.action:SetPoint("BOTTOMRIGHT", -17, 12)
  f.action:SetScript("OnClick", function() ns.Safe("bounties.card", cardAction) end)
  return f
end

local function openPlayer(target, keep)
  card = card or buildCard()
  local f = card
  f.target = target
  identity(f, target)
  if not keep then
    f.gold:SetText("")
    f.kills:SetText("1")
    f.note:SetText("")
  end
  local own = contracts(f)
  f:Show()
  if own then displayOrder(f, "mine", own) else editCard(f) end
end

UI.Dialogs.WFG_BOUNTY_REPLACE = {
  button1 = L.BOUNTY_REPLACE_YES, button2 = L.BOUNTY_REPLACE_NO,
  OnAccept = function(_, data)
    if card.target == data.before then openPlayer(data.target, false) end
  end,
  OnDismiss = function(_, data)
    if card.target == data.before then card:Show() end
  end,
}

function BountiesUI.OpenPlayer(target)
  local f = card
  local dirty = f and (f.mode == "edit" or f.mode == "review")
    and (f.gold:GetText() ~= "" or f.kills:GetText() ~= "1" or f.note:GetText() ~= "")
  if dirty and not samePlayer(f.target, target) then
    clearFocus(f)
    UI.ShowDialog("WFG_BOUNTY_REPLACE", string.format(L.BOUNTY_REPLACE, f.target.name, target.name),
      { before = f.target, target = target })
    return
  end
  openPlayer(target, dirty)
end

--- Le menu garde l'identité de l'unité au clic droit, même si la sélection change ensuite.
function BountiesUI.MenuEntries(unit)
  local ok, target = pcall(menuTarget, unit)
  if not ok or not target then return {} end
  local entries = {
    { text = L.BOUNTY_MENU_ADD, run = function() ns.Safe("bounties.menu", BountiesUI.OpenPlayer, target) end },
  }
  if target.guild then
    entries[#entries + 1] = {
      text = string.format(L.BOUNTY_MENU_ADD_GUILD, target.guild),
      run = function() ns.Safe("bounties.menu", BountiesUI.Prefill, target.guild, true) end,
    }
  end
  return entries
end

if type(Menu) == "table" and type(Menu.ModifyMenu) == "function" then
  local function extend(owner, root, context)
    local unit = type(context) == "table" and (context.unit or context.unitToken)
    if not unit and type(owner) == "table" then unit = owner.unit end
    local entries = BountiesUI.MenuEntries(unit)
    if #entries == 0 then return end
    if root.CreateDivider then root:CreateDivider() end
    for _, entry in ipairs(entries) do root:CreateButton(entry.text, entry.run) end
  end
  for _, tag in ipairs({ "MENU_UNIT_ENEMY_PLAYER", "MENU_UNIT_TARGET", "MENU_UNIT_FOCUS", "MENU_UNIT_PLAYER" }) do
    pcall(Menu.ModifyMenu, tag, function(...)
      local ok, err = pcall(extend, ...)
      if not ok and ns.Store then ns.Store.LogError("bounties.menu", err) end
    end)
  end
elseif type(UnitPopup_ShowMenu) == "function" and type(UIDropDownMenu_AddButton) == "function" then
  hooksecurefunc("UnitPopup_ShowMenu", function(_, _, unit)
    if (UIDROPDOWNMENU_MENU_LEVEL or 1) ~= 1 then return end
    for _, entry in ipairs(BountiesUI.MenuEntries(unit)) do
      UIDropDownMenu_AddButton({ text = entry.text, notCheckable = true, func = entry.run })
    end
  end)
end
