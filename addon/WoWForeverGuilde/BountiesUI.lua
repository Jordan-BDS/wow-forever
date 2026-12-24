-- Primes manuelles. Liste et formulaire escamotable, également accessible depuis Wanted.
-- L'annulation utilise un bouton dédié et la confirmation de l'addon.
-- Clic droit sur le portrait d'un joueur adverse (cible, focus) : « Ajouter une prime » ouvre cet onglet, le nom
-- rempli ; « Prime sur la guilde … » fait de même pour sa guilde. L'entrée passe par le menu du jeu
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
local frame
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
  if not frame or not ns.UI.Shown("bounties") or pending then return end
  pending = true
  C_Timer.After(ns.Data.ROSTER_REFRESH, function()
    pending = false
    ns.Safe("bounties.render", BountiesUI.Render)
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

-- --- clic droit sur un portrait --------------------------------------------------------------------------------

--- Ce que le menu de cette unité propose : le nom du joueur adverse et sa guilde ; nil si ce n'en est pas un ou
--- si son nom est illisible.
local function menuTarget(unit)
  if type(unit) ~= "string" then return nil end
  local okPlayer, player = pcall(UnitIsPlayer or function() end, unit)
  local okAttack, hostile = pcall(UnitCanAttack or function() end, "player", unit)
  if not (okPlayer and ns.plain(player) == true and okAttack and ns.plain(hostile) == true) then return nil end
  local name = ns.UnitDisplayName(unit)
  if not name then return nil end
  return name, ns.UnitGuild(unit)
end

--- Les entrées à ajouter au menu d'une unité : { { text, run }, … }, vide si rien à proposer. Exposé pour les tests.
function BountiesUI.MenuEntries(unit)
  local ok, name, guild = pcall(menuTarget, unit)
  if not ok or not name then return {} end
  local entries = {
    { text = L.BOUNTY_MENU_ADD, run = function() ns.Safe("bounties.menu", BountiesUI.Prefill, name, false) end },
  }
  if guild then
    entries[#entries + 1] = {
      text = string.format(L.BOUNTY_MENU_ADD_GUILD, guild),
      run = function() ns.Safe("bounties.menu", BountiesUI.Prefill, guild, true) end,
    }
  end
  return entries
end

if type(Menu) == "table" and type(Menu.ModifyMenu) == "function" then
  local function extend(_, root, context)
    local entries = BountiesUI.MenuEntries(type(context) == "table" and context.unit or nil)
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
