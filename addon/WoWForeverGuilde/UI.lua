-- Fenêtre /mf, dialogues et annonces. Les écrans sont construits à la demande.
-- Conserver les modules existants : le client ne relit le .toc qu’au lancement du jeu.
local ADDON, ns = ...

local UI = {}
ns.UI = UI
local L = ns.L

function UI.Ago(ts)
  if not ts then return "?" end
  local delta = ns.now() - ts
  if delta < 60 then return L.JUST_NOW end
  if delta < 3600 then return string.format(L.MINUTES_AGO, math.floor(delta / 60)) end
  if delta < 48 * 3600 then return string.format(L.HOURS_AGO, math.floor(delta / 3600)) end
  return string.format(L.DAYS_AGO, math.floor(delta / 86400))
end

local function duration(seconds)
  local h = math.floor(seconds / 3600)
  local m = math.floor((seconds % 3600) / 60)
  if h > 0 then return string.format("%d h %02d", h, m) end
  return string.format("%d min", m)
end

local function dateText(ts)
  return ts and date("%d/%m/%Y", ts) or "?"
end

-- --- helpers de construction -------------------------------------------------------------------

-- Une texture paysage de 700 × 64 puis deux rangées de dix icônes blanches de 32 × 32.
local ART = "Interface\\AddOns\\" .. ADDON .. "\\Feralas"
UI.ArtPath = ART
UI.HasArt = not ns.VersionNewer("0.8.0", ns.TOC_VERSION)
local WHITE = "Interface\\Buttons\\WHITE8X8"
local ICONS = { history = 0, roster = 1, workshop = 16, wanted = 2, bounties = 3, collect = 4, settings = 5,
  pin = 6, swords = 7, chat = 8, arrow = 9, check = 10, plus = 11, ice = 12, shield = 13,
  leaf = 14, bow = 15, flame = 16, star = 17, up = 18, horn = 19 }
local GOLD, SOFT = { 1, .82, .48 }, { .76, .82, .81 }
local BORDER, BRASS = { .26, .32, .32 }, { .68, .53, .30 }
local SURFACE, INSET = { .09, .14, .15 }, { .045, .08, .09 }
local STYLES = {
  normal = { { .15, .20, .21 }, { .44, .39, .29 } },
  primary = { { .37, .24, .10 }, BRASS },
  danger = { { .36, .13, .11 }, { .68, .34, .23 } },
  active = { { .23, .19, .12 }, BRASS },
  quiet = { INSET, BORDER },
}
local window, current
local WINDOW_WIDTH, WINDOW_HEIGHT, PANEL_TOP = 700, 512, 96
UI.LIST_WIDTH, UI.ROW_HEIGHT = 648, 30

local function surface(f, bg, edge, size)
  f:SetBackdrop({ bgFile = WHITE, edgeFile = WHITE, edgeSize = size or 1 })
  f:SetBackdropColor(unpack(bg or SURFACE))
  f:SetBackdropBorderColor(unpack(edge or BORDER))
end
UI.Surface = surface

local function rect(parent, x, y, w, h, color, layer)
  local t = parent:CreateTexture(nil, layer or "BACKGROUND")
  t:SetPoint("TOPLEFT", x, -y)
  t:SetSize(w, h)
  t:SetTexture(WHITE)
  t:SetVertexColor(unpack(color))
  return t
end
UI.Rect = rect

function UI.SetIcon(t, key, tint)
  if not UI.HasArt then t:Hide() return end
  local i = ICONS[key]
  local u, v = 704 + (i % 10) * 32, math.floor(i / 10) * 32
  t:SetTexture(ART)
  t:SetTexCoord((u + 1) / 1024, (u + 31) / 1024, (v + 1) / 64, (v + 31) / 64)
  t:SetVertexColor(unpack(tint or GOLD))
end

local function icon(parent, key, x, y, size, tint)
  local t = parent:CreateTexture(nil, "ARTWORK")
  UI.SetIcon(t, key, tint)
  t:SetSize(size, size)
  t:SetPoint("TOPLEFT", x, -y)
  return t
end
UI.Icon = icon

local function label(parent, text, x, y, width, font, align, wrap)
  local s = parent:CreateFontString(nil, "OVERLAY", font or "GameFontHighlightSmall")
  s:SetPoint("TOPLEFT", x, -y)
  s:SetWidth(width)
  s:SetJustifyH(align or "LEFT")
  s:SetWordWrap(wrap == true)
  s:SetText(text or "")
  return s
end
UI.Label = label

local function scrollList(panel, top, bottom)
  local scroll = CreateFrame("ScrollFrame", nil, panel, "UIPanelScrollFrameTemplate")
  scroll:SetPoint("TOPLEFT", 16, -top)
  scroll:SetPoint("BOTTOMRIGHT", -36, bottom or 16)
  local content = CreateFrame("Frame", nil, scroll)
  content:SetSize(UI.LIST_WIDTH, UI.ROW_HEIGHT)
  scroll:SetScrollChild(content)
  panel.scroll, panel.content = scroll, content
  return content
end
UI.ScrollList = scrollList

local function paintButton(b, style)
  local theme = STYLES[style or "normal"]
  b:SetBackdropColor(unpack(theme[1]))
  b:SetBackdropBorderColor(unpack(theme[2]))
  b:SetNormalFontObject(style == "active" and "GameFontNormal" or "GameFontHighlightSmall")
  if style == "active" then b.mark:Show() else b.mark:Hide() end
end
UI.PaintButton = paintButton

local function makeButton(parent, text, width, style)
  local b = CreateFrame("Button", nil, parent, "BackdropTemplate")
  b:SetSize(width or 160, 26)
  surface(b)
  b:SetHighlightFontObject("GameFontNormalSmall")
  b:SetDisabledFontObject("GameFontDisableSmall")
  b:SetHighlightTexture("Interface\\QuestFrame\\UI-QuestTitleHighlight", "ADD")
  b.mark = rect(b, 2, 23, (width or 160) - 4, 2, GOLD, "ARTWORK")
  paintButton(b, style)
  b:SetText(text)
  return b
end
UI.MakeButton = makeButton

local function makeFrame(name, width, height, title)
  local f = CreateFrame("Frame", name, UIParent, "BackdropTemplate")
  f:SetSize(width, height)
  f:SetPoint("CENTER")
  f:SetMovable(true)
  f:EnableMouse(true)
  f:RegisterForDrag("LeftButton")
  f:SetScript("OnDragStart", f.StartMoving)
  f:SetScript("OnDragStop", f.StopMovingOrSizing)
  f:SetFrameStrata("DIALOG")
  surface(f, SURFACE, BRASS, 2)
  if UI.HasArt then
    f.banner = f:CreateTexture(nil, "BACKGROUND", nil, 1)
    f.banner:SetPoint("TOPLEFT", 3, -3)
    f.banner:SetSize(width - 6, 55)
    f.banner:SetTexture(ART)
    -- L'ancien blason occupe les 64 premiers pixels du paysage.
    f.banner:SetTexCoord(64 / 1024, 700 / 1024, 0, 1)
  end
  f.crest = f:CreateTexture(nil, "ARTWORK")
  f.crest:SetSize(44, 44)
  f.crest:SetPoint("TOPLEFT", 10, -8)
  f.crest:SetTexture(ns.Data.ICON)
  f.title = label(f, title, 64, 20, 185, "GameFontNormalLarge")
  f.title:SetTextColor(1, .89, .65)
  local close = CreateFrame("Button", nil, f, "UIPanelCloseButton")
  close:SetPoint("TOPRIGHT", -4, -4)
  f:Hide()
  tinsert(UISpecialFrames, name)
  return f
end

-- --- recharger l'interface ---------------------------------------------------------------------------
--
-- Ce client refuse ReloadUI() à un addon, même sur un clic et hors combat (ADDON_ACTION_BLOCKED : Reload(), vu
-- chez tout le monde) : seule la commande /reload du jeu recharge. Un bouton « recharger » ne recharge donc pas
-- lui-même : quand la souris arrive dessus, un bouton sécurisé (macro « /reload ») vient le recouvrir et c'est lui
-- qui reçoit le clic. Il est rattaché à UIParent, pas à nos fenêtres (elles ne pourraient plus s'ouvrir ni se
-- fermer en combat), et se cache quand la souris le quitte ou que le combat commence. En combat le jeu interdit
-- de le poser : le clic dit alors de taper /reload.
local reloadCover = nil

local function locked() return (InCombatLockdown and InCombatLockdown()) and true or false end

local function buildReloadCover()
  local cover = CreateFrame("Button", "WoWForeverGuildeReload", UIParent, "SecureActionButtonTemplate")
  cover:SetFrameStrata("TOOLTIP")
  cover:RegisterForClicks("AnyUp", "AnyDown")
  cover:SetAttribute("type", "macro")
  cover:SetAttribute("macrotext", "/reload")
  local glow = cover:CreateTexture(nil, "HIGHLIGHT")
  glow:SetAllPoints()
  if glow.SetColorTexture then glow:SetColorTexture(1, 1, 1, 0.12) end
  -- Ce qu'il faut noter avant de recharger (la tentative de mise à jour), une fois : le clic passe deux fois ici,
  -- à l'appui et au relâchement.
  cover:SetScript("PreClick", function(self)
    local before = self.before
    self.before = nil
    if before then ns.Safe("ui.reload", before) end
  end)
  cover:SetScript("OnLeave", function(self) if not locked() then self:Hide() end end)
  cover:RegisterEvent("PLAYER_REGEN_DISABLED") -- le combat commence : encore un instant pour le retirer
  cover:SetScript("OnEvent", function(self) self:Hide() end)
  cover:Hide()
  return cover
end

local function coverWithReload(button)
  if locked() then return end
  if button.reloadWhen and not button.reloadWhen() then return end
  local left, bottom = button:GetLeft(), button:GetBottom()
  if not left or not bottom then return end
  reloadCover = reloadCover or buildReloadCover()
  local scale = button:GetEffectiveScale() / UIParent:GetEffectiveScale()
  reloadCover:ClearAllPoints()
  reloadCover:SetPoint("BOTTOMLEFT", UIParent, "BOTTOMLEFT", left * scale, bottom * scale)
  reloadCover:SetSize(button:GetWidth() * scale, button:GetHeight() * scale)
  reloadCover.before = button.reloadBefore
  reloadCover:Show()
end

--- Fait de ce bouton un bouton « recharger l'interface ». `before()` : appelé juste avant le rechargement ;
--- `when()` : le bouton ne recharge que si elle répond vrai (un bouton de dialogue sert à plusieurs questions).
--- Son propre OnClick ne sert plus que si le bouton sécurisé n'a pas pu se poser : voir UI.ReloadBlocked.
function UI.MakeReloadButton(button, before, when)
  button.reloadBefore, button.reloadWhen = before, when
  button:HookScript("OnEnter", function(self) ns.Safe("ui.reload", coverWithReload, self) end)
  return button
end

--- Le rechargement n'a pas pu partir d'ici (combat, commande /mf) : dire de taper /reload.
function UI.ReloadBlocked() ns.Print(L.RELOAD_TYPE) end

local function hideReloadCover()
  if reloadCover and not locked() then reloadCover:Hide() end
end

local function makeCheck(parent, label, get, set)
  local c = CreateFrame("CheckButton", nil, parent, "UICheckButtonTemplate")
  c:SetSize(24, 24)
  c.text = c:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  c.text:SetPoint("LEFT", c, "RIGHT", 2, 0)
  c.text:SetText(label)
  c.get = get
  c:SetScript("OnShow", function(self) self:SetChecked(get()) end)
  c:SetScript("OnClick", function(self) set(self:GetChecked() and true or false) end)
  return c
end
UI.MakeCheck = makeCheck

-- Listes partagées par les écrans de guilde et de chasse.
function UI.MakeColumnHeaders(parent, columns, y)
  local bar = CreateFrame("Frame", nil, parent)
  bar:SetSize(UI.LIST_WIDTH, 23)
  bar:SetPoint("TOPLEFT", 16, y)
  rect(bar, 0, 0, UI.LIST_WIDTH, 23, INSET)
  parent.bar, parent.columnHeaders = bar, {}
  for i, column in ipairs(columns) do
    local header = label(bar, column[1], column[2], 5, column[3], nil, column[4])
    header:SetTextColor(unpack(SOFT))
    parent.columnHeaders[i] = header
  end
end

function UI.MakeRow(parent, columns, index, height)
  height = height or UI.ROW_HEIGHT
  local row = CreateFrame("Button", nil, parent)
  row:SetSize(UI.LIST_WIDTH, height)
  row:SetPoint("TOPLEFT", 0, -(index - 1) * height)
  row:SetHighlightTexture("Interface\\QuestFrame\\UI-QuestTitleHighlight", "ADD")
  if index % 2 == 0 then rect(row, 0, 0, UI.LIST_WIDTH, height, { 1, 1, 1, .028 }) end
  rect(row, 0, height - 1, UI.LIST_WIDTH, 1, { 1, 1, 1, .08 })
  row.cells = {}
  for i, column in ipairs(columns) do
    row.cells[i] = label(row, "", column[2], (height - 12) / 2, column[3], nil, column[4])
  end
  return row
end

function UI.FillRow(row, line)
  for i, cell in ipairs(row.cells) do cell:SetText(line.cells[i] or "") end
end

-- Les commandes directes conservent leurs clés. Nouveautés et Diagnostic utilisent
-- la barre de Réglages et ne prennent pas de place dans la barre principale.
local tabs, tabOrder = {}, {}
local section = "settings"
local function primary(key)
  return (key == "news" or key == "diag") and "settings" or key
end

function UI.AddTab(def)
  tabs[def.key] = def
  if primary(def.key) ~= def.key then return end
  tabOrder[#tabOrder + 1] = def.key
  table.sort(tabOrder, function(a, b) return tabs[a].order < tabs[b].order end)
end

function UI.Shown(key)
  return window ~= nil and window:IsShown() and current == key
end

local function refreshHeader()
  local unsaved = ns.now() - (ns.lastWrite or ns.sessionStart or ns.now())
  local late = unsaved >= ns.Data.RELOAD_REMINDER_SECONDS
  window.session:SetText(string.format(L.SESSION_UNSAVED, duration(unsaved)))
  window.session:SetTextColor(unpack(late and GOLD or SOFT))
end

local function paintTabs()
  local fresh = UI.NewsUnseen() ~= nil
  for _, key in ipairs(tabOrder) do
    local b = tabs[key].button
    local on = key == primary(current)
    local color = on and GOLD or SOFT
    b.text:SetTextColor(unpack(color))
    b.icon:SetVertexColor(unpack(color))
    if on then b.line:Show() b.fill:Show() else b.line:Hide() b.fill:Hide() end
    b.fresh = key == "settings" and fresh
    if b.fresh then b.dot:Show() else b.dot:Hide() end
  end
  local settings = primary(current) == "settings"
  local selected = current == "settings" and section or current
  if settings then window.sections:Show() else window.sections:Hide() end
  for key, b in pairs(window.sections.buttons) do
    paintButton(b, key == selected and "active" or "quiet")
    b.fresh = key == "news" and fresh
    if b.fresh then b.dot:Show() else b.dot:Hide() end
  end
end

local function selectTab(key, sub)
  if not tabs[key] then key = tabOrder[1] end
  local def = tabs[key]
  current = key
  if key == "settings" then section = sub or "settings" end
  for other, tab in pairs(tabs) do
    if tab.panel and other ~= key then tab.panel:Hide() end
  end
  if not def.panel then
    def.panel = CreateFrame("Frame", def.name, window)
    def.panel:SetPoint("TOPLEFT", 0, -PANEL_TOP)
    def.panel:SetPoint("BOTTOMRIGHT", 0, 0)
    def.build(def.panel)
  end
  def.panel:Show()
  paintTabs()
  refreshHeader()
  if def.show then ns.Safe("ui." .. key, def.show, def.panel) end
end

local function navigation()
  window.tabs = {}
  rect(window, 3, 58, 694, 35, INSET, "ARTWORK")
  rect(window, 3, 58, 694, 1, BRASS, "ARTWORK")
  rect(window, 3, 93, 694, 1, BORDER, "ARTWORK")
  for i, key in ipairs(tabOrder) do
    local def = tabs[key]
    local b = CreateFrame("Button", nil, window)
    local w = math.floor(694 / #tabOrder)
    b:SetSize(w, 34)
    b:SetPoint("TOPLEFT", 3 + (i - 1) * w, -59)
    b.fill = rect(b, 0, 0, w, 34, { .23, .19, .12 })
    b.line = rect(b, 0, 32, w, 2, GOLD, "ARTWORK")
    b.dot = rect(b, w - 9, 4, 5, 5, { .36, .94, .61 }, "ARTWORK")
    b.icon = icon(b, key, 10, 9, 16)
    b.text = label(b, def.label, 30, 10, w - 36, "GameFontNormal", "CENTER")
    b:SetHighlightTexture("Interface\\QuestFrame\\UI-QuestTitleHighlight", "ADD")
    b:SetScript("OnClick", function() selectTab(key) end)
    def.button, window.tabs[key] = b, b
  end
  local bar = CreateFrame("Frame", nil, window)
  bar:SetSize(668, 68)
  bar:SetPoint("TOPLEFT", 16, -PANEL_TOP)
  window.sections, bar.buttons = bar, {}
  label(bar, L.TAB_SETTINGS, 0, 8, 350, "GameFontNormalLarge")
  local categories = {
    { "settings", L.MAP_CATEGORY }, { "alerts", L.ALERTS_CATEGORY }, { "data", L.DATA_CATEGORY },
    { "news", L.TAB_NEWS }, { "diag", L.TAB_DIAG },
  }
  for i, item in ipairs(categories) do
    local key = item[1]
    local b = makeButton(bar, item[2], 128)
    b:SetPoint("TOPLEFT", (i - 1) * 134, -36)
    b.dot = rect(b, 119, 4, 5, 5, { .36, .94, .61 }, "ARTWORK")
    b:SetScript("OnClick", function()
      if key == "news" or key == "diag" then selectTab(key) else selectTab("settings", key) end
    end)
    bar.buttons[key] = b
  end
end

local function buildWindow()
  window = makeFrame("WoWForeverGuildeFrame", WINDOW_WIDTH, WINDOW_HEIGHT, L.TITLE)
  window:SetClampedToScreen(true)
  window.version = label(window, "v" .. tostring(ns.VERSION), 216, 25, 66)
  window.save = makeButton(window, L.SAVE_NOW, 166, "primary")
  window.save:SetPoint("TOPRIGHT", -40, -26)
  window.save:SetScript("OnClick", UI.ReloadBlocked)
  UI.MakeReloadButton(window.save)
  window.session = label(window, "", 423, 9, 237, nil, "RIGHT")
  window:SetScript("OnHide", hideReloadCover)
  local elapsed = 0
  window:SetScript("OnUpdate", function(_, dt)
    elapsed = elapsed + dt
    if elapsed < 1 then return end
    elapsed = 0
    if current == "roster" then ns.Safe("roster.tick", ns.RosterUI.Tick) end
    local minute = math.floor(ns.now() / 60)
    if window.minute ~= minute then
      window.minute = minute
      refreshHeader()
      local tab = tabs[current]
      if tab and tab.refresh then ns.Safe("ui.refresh", tab.refresh) end
    end
  end)
  local saved = ns.db and ns.db.settings.windowPoint
  if type(saved) == "table" and saved[1] then
    window:ClearAllPoints()
    window:SetPoint(saved[1], UIParent, saved[2] or saved[1], saved[3] or 0, saved[4] or 0)
  end
  window:SetScript("OnDragStop", function(self)
    self:StopMovingOrSizing()
    local point, _, relative, x, y = self:GetPoint(1)
    if point and ns.db then ns.db.settings.windowPoint = { point, relative, x, y } end
  end)

  navigation()
end

--- Ouvre la fenêtre sur un onglet : celui demandé, sinon le premier (l'historique).
function UI.Open(key, sub)
  if not window then buildWindow() end
  window:Show()
  selectTab(key or tabOrder[1], sub)
end

--- /mf et ses variantes : ouvre la fenêtre (sur l'onglet demandé), ou la ferme si elle y est déjà.
function UI.Toggle(key)
  if window and window:IsShown() and (not key or key == current) then
    window:Hide()
    return
  end
  UI.Open(key)
end

-- --- onglet Historique : les derniers décès et victoires de la guilde ---------------------------------------
--
-- Premier onglet, celui sur lequel la fenêtre s'ouvre. Chaque avis de décès, victoire honorable ou prime
-- encaissée y est noté avec la phrase et le pied de son popup, que les popups soient affichés ou non
-- (`db.history`, niveau compte, HISTORY_MAX entrées). Le plus récent en haut. On n'y trouve que ce que cet
-- addon a reçu : rien de ce qui s'est passé jeu fermé.

local HISTORY_ROW = 50
local HISTORY_KIND = {
  death = { label = L.HISTORY_DEATH, icon = "wanted", color = { 1, .58, .48 } },
  kill = { label = L.HISTORY_KILL, icon = "swords", color = { .5, .9, .58 } },
  bounty = { label = L.HISTORY_BOUNTY, icon = "star", color = GOLD },
  level = { label = L.HISTORY_LEVEL, icon = "up", color = { .4, .78, 1 } },
}
local historyKeys = {} -- clé de popup → son entrée, pour la session : un popup corrigé sur place corrige l'entrée
local historyPanel
local historyRows = {}

--- Lignes à afficher, la plus récente d'abord : { text, sub, kind, entry }. Exposé pour les tests.
function UI.HistoryLines()
  local history = (ns.db and ns.db.history) or {}
  local lines = {}
  for i = #history, 1, -1 do
    local entry = history[i]
    local kind = HISTORY_KIND[entry.kind] or HISTORY_KIND.death
    local sub = UI.Ago(entry.t) .. " · " .. kind.label
    if entry.footer and entry.footer ~= "" then sub = sub .. " · " .. entry.footer end
    lines[#lines + 1] = { text = entry.text or "", sub = sub, kind = entry.kind, entry = entry }
  end
  return lines
end

local function historyRow(i)
  local row = historyRows[i]
  if not row then
    row = UI.MakeRow(historyPanel.content, {}, i, HISTORY_ROW)
    row.text = label(row, "", 38, 8, 518, "GameFontHighlight")
    row.sub = label(row, "", 38, 27, 593)
    row.age = label(row, "", 557, 9, 84, nil, "RIGHT")
    row.icon = icon(row, "history", 6, 14, 22)
    -- Une phrase trop longue pour la ligne se lit en entier au survol.
    row:SetScript("OnEnter", function(self)
      if not GameTooltip or not self.line then return end
      GameTooltip:SetOwner(self, "ANCHOR_CURSOR")
      GameTooltip:ClearLines()
      GameTooltip:AddLine(self.line.text, 1, 1, 1, true)
      GameTooltip:AddLine(self.line.sub, 0.7, 0.7, 0.7, true)
      GameTooltip:Show()
    end)
    row:SetScript("OnLeave", function() if GameTooltip then GameTooltip:Hide() end end)
    historyRows[i] = row
  end
  return row
end

local function renderHistory()
  if not historyPanel or not UI.Shown("history") then return end
  local all, lines = UI.HistoryLines(), {}
  local filter = historyPanel.filter
  for key, b in pairs(historyPanel.filters) do paintButton(b, filter == key and "active" or "quiet") end
  for _, line in ipairs(all) do
    if filter == "all" or filter == line.kind then lines[#lines + 1] = line end
  end
  historyPanel.empty:SetText(#all > 0 and L.HISTORY_NONE or L.HISTORY_EMPTY)
  for i, line in ipairs(lines) do
    local row = historyRow(i)
    local kind = HISTORY_KIND[line.kind] or HISTORY_KIND.death
    row.text:SetText(line.text)
    UI.SetIcon(row.icon, kind.icon, kind.color)
    local tag = line.kind == "bounty" and L.WANTED_BUTTON or kind.label
    local footer = line.entry.footer or ""
    row.sub:SetTextColor(unpack(kind.color))
    row.sub:SetText(tag .. (footer ~= "" and " · " .. footer or ""))
    row.age:SetText(UI.Ago(line.entry.t))
    row.age:SetTextColor(unpack(SOFT))
    row.line = line
    row:Show()
  end
  for i = #lines + 1, #historyRows do
    historyRows[i]:Hide()
    historyRows[i].line = nil
  end
  historyPanel.content:SetSize(UI.LIST_WIDTH, math.max(#lines, 1) * HISTORY_ROW)
  if #lines == 0 then historyPanel.empty:Show() else historyPanel.empty:Hide() end
end

--- Note un décès, une victoire ou une prime dans l'historique. `key` : la clé de son popup ; le même popup
--- corrigé dans la minute (un chasseur de plus, un nom qui arrive, une mort PvE requalifiée en PvP) corrige son
--- entrée au lieu d'en ajouter une.
function UI.Remember(kind, key, text, footer)
  local db = ns.db
  if not db then return end
  db.history = db.history or {}
  local now = ns.now()
  local entry = key and historyKeys[key] or nil
  if entry and now - entry.t <= ns.Data.HISTORY_MERGE then
    entry.text, entry.footer = text, footer
  else
    entry = { t = now, kind = kind, text = text, footer = footer }
    table.insert(db.history, entry)
    while #db.history > ns.Data.HISTORY_MAX do table.remove(db.history, 1) end
    if key then historyKeys[key] = entry end
  end
  renderHistory()
end

local function buildHistory(panel)
  historyPanel = panel
  label(panel, L.TAB_HISTORY, 16, 12, 175, "GameFontNormalLarge")
  panel.filters = {}
  for i, item in ipairs({
    { "all", L.HISTORY_ALL }, { "death", L.HISTORY_DEATHS }, { "kill", L.HISTORY_KILLS },
    { "bounty", L.WANTED_BUTTON }, { "level", L.HISTORY_LEVELS },
  }) do
    local kind = item[1]
    local b = makeButton(panel, item[2], 89)
    b:SetPoint("TOPLEFT", 214 + (i - 1) * 94, -7)
    b:SetScript("OnClick", function()
      panel.filter = kind
      panel.scroll:SetVerticalScroll(0)
      renderHistory()
    end)
    panel.filters[kind] = b
  end
  panel.filter = "all"
  scrollList(panel, 43, 42)
  panel.empty = label(panel, "", 24, 54, 626, nil, nil, true)
  label(panel, "/mf historique", 16, 386, 165)
end

UI.AddTab({ key = "history", order = 0, label = L.TAB_HISTORY, name = "WoWForeverGuildeHistory", build = buildHistory, show = renderHistory, refresh = renderHistory })

-- --- onglet Collecte : personnages du compte, état de la collecte, export ------------------------------
--
-- Deux vues dans le même panneau : l'état (par défaut) et le code d'export, pour qui n'a pas le compagnon.

local main -- la vue « état »
local exportFrame -- la vue « export », construite à la première demande
local STATUS_ORDER = { "identity", "talents", "professions", "reputation", "pvp", "pve", "gathering", "wanted" }
local STATUS_LABEL = {
  identity = L.STATUS_IDENTITY, talents = L.STATUS_TALENTS, professions = L.STATUS_PROFESSIONS,
  reputation = L.STATUS_REPUTATION, pvp = L.STATUS_PVP, pve = L.STATUS_PVE, gathering = L.STATUS_GATHERING,
  wanted = L.STATUS_WANTED,
}

local function collector(name)
  for _, def in ipairs(ns.collectors) do if def.name == name then return def end end
end

local function defaultStatus(char, name)
  local at = char[name .. "_at"] or char[name .. "s_at"]
  return at and string.format(L.UP_TO_DATE, UI.Ago(at)) or L.NEVER_READ
end

local function buildCollect(panel)
  main = CreateFrame("Frame", nil, panel)
  main:SetAllPoints(panel)
  panel.status = main

  main.statusHeader = label(main, "", 16, 10, 342, "GameFontNormalLarge")
  main.exportButton = makeButton(main, L.EXPORT_MANUAL, 146, "primary")
  main.exportButton:SetPoint("TOPRIGHT", -16, -7)
  main.exportButton:SetScript("OnClick", UI.ShowExport)
  main.included = makeButton(main, "", 160)
  main.included:SetPoint("TOPRIGHT", -170, -7)
  main.included:SetScript("OnClick", function() UI.Open("settings", "data") end)
  rect(main, 16, 44, 668, 38, INSET)
  main.action = label(main, "", 26, 50, 648, "GameFontNormalSmall", nil, true)
  main.charHeader = label(main, L.CHARACTERS, 16, 94, 200, "GameFontNormal")
  main.since = label(main, "", 228, 94, 450, nil, "RIGHT")
  main.charLines = {}
  local chars = CreateFrame("ScrollFrame", nil, main, "UIPanelScrollFrameTemplate")
  chars:SetPoint("TOPLEFT", 16, -116)
  chars:SetSize(177, 221)
  main.characters = CreateFrame("Frame", nil, chars)
  main.characters:SetSize(177, 36)
  chars:SetScrollChild(main.characters)
  -- Des statuts longs (plusieurs métiers) défilent indépendamment des personnages.
  local content = scrollList(main, 116, 79)
  main.scroll:ClearAllPoints()
  main.scroll:SetPoint("TOPLEFT", 228, -116)
  main.scroll:SetPoint("BOTTOMRIGHT", -36, 79)
  main.statusLines, main.labels = {}, {}
  for _, name in ipairs(STATUS_ORDER) do
    main.labels[name] = label(content, STATUS_LABEL[name], 0, 0, 165, "GameFontNormalSmall", nil, true)
    main.statusLines[name] = label(content, "", 170, 0, 261, nil, "RIGHT", true)
  end
  rect(main, 16, 345, 668, 1, BORDER)
  main.lastWrite = label(main, "", 16, 355, 660)
  main.hint = label(main, L.COLLECT_INFO, 16, 377, 662, nil, nil, true)
end

function UI.Refresh()
  if not main or not main:IsShown() or not UI.Shown("collect") then return end
  local db, char = ns.db, ns.char
  local guids = {}
  for guid, entry in pairs(db.characters) do if entry.name then guids[#guids + 1] = guid end end
  table.sort(guids, function(a, b) return (db.characters[a].updated_at or 0) > (db.characters[b].updated_at or 0) end)
  for i, guid in ipairs(guids) do
    local e = db.characters[guid]
    local line = main.charLines[i]
    if not line then
      local y = (i - 1) * 38
      line = label(main.characters, "", 0, y, 177, "GameFontHighlight")
      line.detail = label(main.characters, "", 0, y + 16, 177)
      line.detail:SetTextColor(unpack(SOFT))
      main.charLines[i] = line
    end
    local status = guid == (char and char.guid) and L.CHAR_CONNECTED or UI.Ago(e.updated_at)
    if db.settings.excluded[guid] then status = L.COLLECT_EXCLUDED end
    local class = ns.ClassLabel(e.class)
    line:SetText(ns.ClassColored(e.name, e.class))
    line.detail:SetText((class ~= "" and class .. " " or "") .. tostring(e.level or 0) .. " · " .. status)
    line:Show()
    line.detail:Show()
  end
  for i = #guids + 1, #main.charLines do
    main.charLines[i]:Hide()
    main.charLines[i].detail:Hide()
  end
  main.characters:SetSize(177, math.max(1, #guids) * 38)
  if char then
    main.statusHeader:SetText(string.format(L.COLLECT, char.name or "?"))
    main.since:SetText(string.format(L.COUNTING_SINCE, dateText(char.counting_since)))
    local missing = ns.ProfessionsNeverRead and ns.ProfessionsNeverRead(char) or {}
    local excluded = ns.Store.IsExcluded(char.guid)
    main.included:SetText(excluded and L.COLLECT_EXCLUDED or L.COLLECT_INCLUDED)
    main.action:SetText(#missing > 0 and string.format(L.COLLECT_MISSING, table.concat(missing, ", ")) or L.COLLECT_INFO)
    main.hint:SetText(#missing > 0 and L.COLLECT_INFO or "/mf collecte · /mf export · /mf reglages")
    local y = 0
    for _, name in ipairs(STATUS_ORDER) do
      local def = collector(name)
      local text = def and def.status and select(2, ns.Safe(name .. ".status", def.status, char)) or nil
      if type(text) ~= "string" then text = defaultStatus(char, name) end
      local key, value = main.labels[name], main.statusLines[name]
      key:SetPoint("TOPLEFT", 0, -y)
      value:SetPoint("TOPLEFT", 170, -y)
      value:SetText(text)
      y = y + math.max(key:GetStringHeight(), value:GetStringHeight(), 14) + 10
    end
    main.content:SetSize(436, y)
  end
  main.lastWrite:SetText(db.last_write and string.format(L.LAST_WRITE, UI.Ago(db.last_write)) or L.LAST_WRITE_NEVER)
end

--- L'onglet s'ouvre toujours sur l'état ; l'export se demande (bouton, /mf export).
local function showCollect()
  if exportFrame then exportFrame:Hide() end
  main:Show()
  UI.Refresh()
end

UI.AddTab({ key = "collect", order = 3, label = L.TAB_COLLECT, name = "WoWForeverGuildeCollect", build = buildCollect, show = showCollect, refresh = UI.Refresh })

local fillExport

local function buildExport(panel)
  exportFrame = CreateFrame("Frame", "WoWForeverGuildeExport", panel)
  exportFrame:SetAllPoints(panel)
  local steps = exportFrame:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  label(exportFrame, L.EXPORT_MANUAL, 16, 9, 550, "GameFontNormalLarge")
  steps:SetPoint("TOPLEFT", 16, -43)
  steps:SetWidth(520)
  steps:SetJustifyH("LEFT")
  steps:SetText(L.EXPORT_STEP1 .. "\n" .. L.EXPORT_STEP2 .. "\n|cff9a9a9a" .. L.EXPORT_STEP3 .. "|r")
  exportFrame.meta = exportFrame:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
  exportFrame.meta:SetPoint("TOPLEFT", 16, -104)

  local scroll = CreateFrame("ScrollFrame", nil, exportFrame, "UIPanelScrollFrameTemplate")
  scroll:SetPoint("TOPLEFT", 16, -120)
  scroll:SetPoint("BOTTOMRIGHT", -36, 80)
  local box = CreateFrame("EditBox", nil, scroll)
  box:SetMultiLine(true)
  box:SetAutoFocus(false)
  box:SetFontObject(ChatFontSmall or GameFontHighlightSmall)
  box:SetWidth(WINDOW_WIDTH - 60)
  box:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
  box:SetScript("OnTextChanged", function(self, user)
    if user and exportFrame.code and self:GetText() ~= exportFrame.code then self:SetText(exportFrame.code) end
  end)
  scroll:SetScrollChild(box)
  exportFrame.box = box

  exportFrame.content = exportFrame:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  exportFrame.content:SetPoint("BOTTOMLEFT", 16, 56)
  exportFrame.content:SetWidth(520)
  exportFrame.content:SetJustifyH("LEFT")
  local back = makeButton(exportFrame, L.EXPORT_BACK, 150)
  back:SetPoint("BOTTOMLEFT", 12, 12)
  back:SetScript("OnClick", showCollect)
  local selectAll = makeButton(exportFrame, L.SELECT_ALL, 150)
  selectAll:SetPoint("LEFT", back, "RIGHT", 8, 0)
  selectAll:SetScript("OnClick", function() box:SetFocus() box:HighlightText() end)
  local regen = makeButton(exportFrame, L.REGENERATE, 120)
  regen:SetPoint("LEFT", selectAll, "RIGHT", 8, 0)
  regen:SetScript("OnClick", function() fillExport() end)
  local warn = exportFrame:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
  warn:SetPoint("BOTTOMRIGHT", -16, 12)
  warn:SetWidth(210)
  warn:SetJustifyH("RIGHT")
  warn:SetText(L.TRUNCATED_WARNING)
end

--- Relit le personnage et régénère le code, sélectionné et prêt à copier.
function fillExport()
  local char = ns.char
  if char then
    for _, def in ipairs(ns.collectors) do
      if def.scan then ns.Safe(def.name .. ".scan", def.scan, char) end
    end
    char.updated_at = ns.now()
  end
  local ok, code = ns.Safe("Export.Build", ns.Export.Build, ns.now())
  if not ok then ns.Print("Export impossible : " .. tostring(code)) return end
  exportFrame.code = code
  exportFrame.box:SetText(code)
  exportFrame.meta:SetText(string.format(L.EXPORT_META, string.format("%.1f Ko", #code / 1024)))
  local included, excluded = ns.Export.Describe(ns.db)
  local text = string.format(L.EXPORT_CONTENT, table.concat(included, ", "))
  if #excluded > 0 then text = text .. "  |cff9a9a9a(exclus : " .. table.concat(excluded, ", ") .. ")|r" end
  exportFrame.content:SetText(text)
  exportFrame.box:SetFocus()
  exportFrame.box:HighlightText()
end

--- /mf export, bouton « Export manuel » : l'onglet Collecte, sur le code d'export fraîchement généré.
function UI.ShowExport()
  UI.Open("collect")
  if not exportFrame then buildExport(tabs.collect.panel) end
  main:Hide()
  exportFrame:Show()
  fillExport()
end

-- --- onglet Réglages : toutes les cases, par sujet -------------------------------------------------------

local Notices = {} -- Affichage et essais définis après les dialogues.
local SETTINGS = {
  settings = {
    { "sharePosition", L.SHARE_POSITION, function(on) ns.Positions.SetSharing(on) end },
    { "minimapDots", L.SHARE_MINIMAP, function(on) ns.MapUI.SetMinimap(on) end },
    { "minimapButton", L.MINIMAP_BUTTON, function(on) UI.SetMinimapButton(on) end },
    { "gankAlerts", L.GANK_ALERTS, function(on)
      ns.db.settings.gankAlerts = on
      if not on then UI.HideAlert() end
    end },
  },
  display = {
    { "showDeaths", L.SHOW_DEATHS },
    { "showKills", L.SHOW_KILLS },
    { "showLevels", L.SHOW_LEVELS },
    { "showStreaks", L.SHOW_STREAKS },
    { "wantedAlerts", L.WANTED_ALERTS, function(on) ns.Wanted.SetAlerts(on) end },
    { "bountyAlerts", L.BOUNTY_ALERTS, function(on)
      if ns.Bounties then ns.Bounties.SetAlerts(on) else ns.db.settings.bountyAlerts = on end
    end },
    { "bountyPlates", L.BOUNTY_PLATES, function(on)
      if ns.Nameplates then ns.Nameplates.SetEnabled(on) else ns.db.settings.bountyPlates = on end
    end },
  },
  sounds = {
    { "soundDeaths", L.SOUND_DEATHS },
    { "soundLevels", L.SOUND_LEVELS },
    { "soundStreaks", L.SOUND_STREAKS },
  },
  announce = {
    { "announceDeaths", L.ANNOUNCE_DEATHS },
    { "announceLevels", L.ANNOUNCE_LEVELS },
  },
  data = {
    { "send", L.SEND_CHARACTER,
      function(on) if ns.char then ns.db.settings.excluded[ns.char.guid] = not on or nil end end,
      function() return ns.char ~= nil and not ns.Store.IsExcluded(ns.char.guid) end },
    { "sharePlaytime", L.SHARE_PLAYTIME },
    { "shareTrades", L.SHARE_TRADES },
    { "reloadReminder", L.RELOAD_REMINDER },
    { "scanReload", L.SCAN_RELOAD_SETTING },
  },
}

local function showSettings(panel)
  local alerts = section == "alerts"
  local active = alerts and panel.alertMode or section
  for key, group in pairs(panel.groups) do
    if key == active then group:Show() else group:Hide() end
  end
  for key, b in pairs(panel.modes) do
    if alerts then b:Show() else b:Hide() end
    paintButton(b, key == active and "active" or "quiet")
  end
  for _, check in pairs(panel.checks) do check:SetChecked(check.get()) end
  if active == "appearance" then panel.groups.appearance.refresh() end
  local sharing = ns.Positions.Enabled()
  panel.checks.minimapDots:SetEnabled(sharing)
  panel.checks.gankAlerts:SetEnabled(sharing)
  panel.mapHint:SetText(sharing and L.MAP_DESC or L.MAP_PRIVACY)
  panel.character:SetText(string.format(L.PREF_CHARACTER, ns.char and ns.char.name or "?"))
  panel.title:SetText("/mf reglages")
end

local function buildSettings(panel)
  panel.checks, panel.groups, panel.modes = {}, {}, {}
  panel.alertMode = "display"
  panel.title = label(panel, "", 16, 386, 662, nil, "RIGHT")
  for i, spec in ipairs({ { "display", L.PREF_DISPLAY }, { "appearance", L.PREF_STYLE },
                          { "sounds", L.PREF_SOUNDS }, { "announce", L.PREF_SEND } }) do
    local key = spec[1]
    local button = makeButton(panel, spec[2], 161)
    button:SetPoint("TOPLEFT", 16 + (i - 1) * 167, -78)
    button:SetScript("OnClick", function() panel.alertMode = key showSettings(panel) end)
    panel.modes[key] = button
  end
  for category, items in pairs(SETTINGS) do
    local group = CreateFrame("Frame", nil, panel)
    group:SetAllPoints(panel)
    panel.groups[category] = group
    local y = 112
    if category == "settings" then
      panel.mapHint = label(group, "", 20, 83, 650, nil, nil, true)
    elseif category == "data" then
      panel.character = label(group, "", 20, 83, 650, "GameFontNormal")
    end
    for i, item in ipairs(items) do
      if category == "data" and i == 2 then
        label(group, L.PREF_ACCOUNT, 20, y + 10, 650, "GameFontNormal")
        y = y + 36
      end
      local key, caption, setter, getter = unpack(item)
      local check = makeCheck(group, caption, getter or function() return ns.db.settings[key] == true end,
        function(on)
          if setter then setter(on) else ns.db.settings[key] = on end
          showSettings(panel)
        end)
      check.text:SetWidth(616)
      check.text:SetJustifyH("LEFT")
      check:SetPoint("TOPLEFT", 18, -y - 6)
      if check.SetHitRectInsets then check:SetHitRectInsets(0, -614, 0, 0) end
      panel.checks[key] = check
      rect(group, 16, y + 35, 664, 1, BORDER)
      y = y + 36
    end
    group:Hide()
  end
  panel.groups.appearance = Notices.BuildSettings(panel)
end

UI.AddTab({ key = "settings", order = 4, label = L.TAB_SETTINGS, name = "WoWForeverGuildeSettings", build = buildSettings, show = showSettings })

function UI.OpenAnnouncements()
  UI.Open("settings", "alerts")
  local panel = tabs.settings.panel
  panel.alertMode = "appearance"
  showSettings(panel)
end

-- --- onglet Nouveautés : ce qui change, version par version -----------------------------------------------
--
-- Les notes sont dans ns.CHANGELOG (Locales/frFR.lua), la plus récente d'abord. On ne montre que celles des
-- versions qu'on a : une note écrite d'avance n'apparaît qu'une fois la version installée. La dernière version
-- dont on a lu les notes est retenue (`settings.changelogSeen`) : tant qu'il y en a une plus récente, l'onglet
-- est en vert et une ligne de chat le signale à la connexion.

local function knownNotes()
  local notes = {}
  for _, entry in ipairs(ns.CHANGELOG or {}) do
    if not ns.VersionNewer(entry.version, ns.VERSION) then notes[#notes + 1] = entry end
  end
  return notes
end

--- La version dont les notes n'ont pas encore été lues, s'il y en a une.
function UI.NewsUnseen()
  local newest = knownNotes()[1]
  if not newest or not ns.db then return nil end
  local seen = ns.db.settings.changelogSeen
  if seen and not ns.VersionNewer(newest.version, seen) then return nil end
  return newest.version
end

local function buildNews(panel)
  panel.scroll = CreateFrame("ScrollFrame", nil, panel, "UIPanelScrollFrameTemplate")
  panel.scroll:SetPoint("TOPLEFT", 16, -78)
  panel.scroll:SetPoint("BOTTOMRIGHT", -36, 16)
  panel.content = CreateFrame("Frame", nil, panel.scroll)
  panel.content:SetSize(WINDOW_WIDTH - 60, 100)
  panel.scroll:SetScrollChild(panel.content)
  panel.text = panel.content:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
  panel.text:SetPoint("TOPLEFT", 0, 0)
  panel.text:SetWidth(WINDOW_WIDTH - 70)
  panel.text:SetJustifyH("LEFT")
end

local function showNews(panel)
  local notes = knownNotes()
  local seen = ns.db.settings.changelogSeen
  local out, count = {}, 0
  for i, entry in ipairs(notes) do
    -- Jamais rien lu : seule la dernière version est « nouvelle », pas tout l'historique.
    local fresh = (seen == nil and i == 1) or (seen ~= nil and ns.VersionNewer(entry.version, seen))
    out[#out + 1] = "|cffffd100" .. entry.version .. "|r" .. (fresh and ("  |cff5ad15a" .. L.NEWS_NEW .. "|r") or "")
    for _, note in ipairs(entry.notes or {}) do out[#out + 1] = "  – " .. note end
    out[#out + 1] = ""
    count = count + 2 + #(entry.notes or {})
  end
  panel.text:SetText(#notes > 0 and table.concat(out, "\n") or L.NEWS_EMPTY)
  local height = panel.text.GetStringHeight and panel.text:GetStringHeight() or 0
  panel.content:SetHeight(math.max(height or 0, count * 14, 100))
  if notes[1] then ns.db.settings.changelogSeen = notes[1].version end
  paintTabs()
end

UI.AddTab({
  key = "news", order = 5, label = L.TAB_NEWS, name = "WoWForeverGuildeNews", build = buildNews, show = showNews,
})

-- --- onglet Diagnostic : ce que /mf api et /mf erreurs disent, dans une zone à copier pour le GM ---------------

local function diagReport()
  local lines, client = ns.DiagnosticLines()
  local out = {
    string.format(L.DIAG_HEADER, tostring(ns.VERSION), tostring(ns.TOC_VERSION or "?"),
      client ~= "" and client or L.DIAG_NO_CLIENT, date("%d/%m/%Y %H:%M", ns.now())),
    "",
  }
  for _, line in ipairs(lines) do out[#out + 1] = line end
  out[#out + 1] = ""
  for _, line in ipairs(ns.ErrorLines(10)) do out[#out + 1] = line end
  return table.concat(out, "\n")
end

local function showDiag(panel)
  local ok, report = ns.Safe("diagnostic", diagReport)
  panel.report = ok and report or tostring(report)
  panel.box:SetText(panel.report)
end

local function buildDiag(panel)
  local refresh = makeButton(panel, L.DIAG_REFRESH, 100)
  refresh:SetPoint("TOPLEFT", 16, -76)
  refresh:SetScript("OnClick", function() showDiag(panel) end)
  local send = makeButton(panel, L.DIAG_SEND, 150)
  send:SetPoint("LEFT", refresh, "RIGHT", 8, 0)
  send:SetScript("OnClick", function() ns.Safe("diagnostic", ns.SaveDiagnostic) end)
  local trace = makeButton(panel, L.DIAG_TRACE, 120)
  trace:SetPoint("LEFT", send, "RIGHT", 8, 0)
  trace:SetScript("OnClick", function()
    ns.traceUntil = ns.now() + ns.Data.TRACE_SECONDS
    ns.Print(L.TRACE_ON, ns.Data.TRACE_SECONDS)
  end)
  panel.refresh, panel.send, panel.trace = refresh, send, trace

  local scroll = CreateFrame("ScrollFrame", nil, panel, "UIPanelScrollFrameTemplate")
  scroll:SetPoint("TOPLEFT", 16, -112)
  scroll:SetPoint("BOTTOMRIGHT", -36, 54)
  local box = CreateFrame("EditBox", nil, scroll)
  box:SetMultiLine(true)
  box:SetAutoFocus(false)
  box:SetFontObject(ChatFontSmall or GameFontHighlightSmall)
  box:SetWidth(WINDOW_WIDTH - 60)
  box:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
  -- Zone en lecture seule : une frappe remet le rapport, la sélection et la copie restent possibles.
  box:SetScript("OnTextChanged", function(self, user)
    if user and panel.report and self:GetText() ~= panel.report then self:SetText(panel.report) end
  end)
  scroll:SetScrollChild(box)
  panel.box = box
  panel.hint = panel:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
  panel.hint:SetPoint("BOTTOMLEFT", 16, 18)
  panel.hint:SetWidth(652)
  panel.hint:SetJustifyH("LEFT")
  panel.hint:SetText(L.DIAG_HINT)
end

UI.AddTab({ key = "diag", order = 6, label = L.TAB_DIAG, name = "WoWForeverGuildeDiag", build = buildDiag, show = showDiag })

-- --- bouton de la minimap : un clic ouvre la fenêtre -------------------------------------------------------
--
-- Fait à la main (pas de bibliothèque à embarquer) : un bouton rond accroché au bord de la minimap, qu'on fait
-- glisser autour ; son angle est retenu. Décochable dans les réglages. Sans minimap sur ce client, rien.

local minimapButton

local function placeMinimapButton()
  local angle = math.rad(ns.db.settings.minimapButtonAngle or 215)
  local radius = ((Minimap.GetWidth and Minimap:GetWidth()) or 140) / 2 + 6
  minimapButton:ClearAllPoints()
  minimapButton:SetPoint("CENTER", Minimap, "CENTER", math.cos(angle) * radius, math.sin(angle) * radius)
end

local function buildMinimapButton()
  local button = CreateFrame("Button", "WoWForeverGuildeMinimapButton", Minimap)
  minimapButton = button
  button:SetSize(31, 31)
  button:SetFrameStrata("MEDIUM")
  button:SetFrameLevel(8)
  button:RegisterForClicks("LeftButtonUp", "RightButtonUp")
  button:RegisterForDrag("LeftButton")
  button:SetHighlightTexture("Interface\\Minimap\\UI-Minimap-ZoomButton-Highlight")
  button.icon = button:CreateTexture(nil, "BACKGROUND")
  button.icon:SetSize(19, 19)
  button.icon:SetPoint("TOPLEFT", 6, -6)
  button.icon:SetTexture(ns.Data.ICON)
  button.border = button:CreateTexture(nil, "OVERLAY")
  button.border:SetSize(53, 53)
  button.border:SetPoint("TOPLEFT", 0, 0)
  button.border:SetTexture("Interface\\Minimap\\MiniMap-TrackingBorder")
  button:SetScript("OnClick", function(_, mouse)
    if mouse == "RightButton" then UI.Toggle("settings") else UI.Toggle() end
  end)
  -- Glissé : le bouton suit le curseur autour de la minimap, l'angle est retenu au fur et à mesure.
  button:SetScript("OnDragStart", function(self)
    self:SetScript("OnUpdate", function()
      local cx, cy = Minimap:GetCenter()
      local px, py = GetCursorPosition()
      local scale = Minimap:GetEffectiveScale()
      if not cx or not px or not scale or scale == 0 then return end
      ns.db.settings.minimapButtonAngle = math.deg(math.atan2(py / scale - cy, px / scale - cx)) % 360
      placeMinimapButton()
    end)
  end)
  button:SetScript("OnDragStop", function(self) self:SetScript("OnUpdate", nil) end)
  button:SetScript("OnEnter", function(self)
    if not GameTooltip then return end
    GameTooltip:SetOwner(self, "ANCHOR_LEFT")
    GameTooltip:ClearLines()
    GameTooltip:AddLine(L.TITLE .. " |cff9a9a9av" .. tostring(ns.VERSION) .. "|r", 1, 0.82, 0)
    GameTooltip:AddLine(L.MINIMAP_BUTTON_HINT, 0.9, 0.9, 0.9)
    local unseen = UI.NewsUnseen()
    if unseen then GameTooltip:AddLine(string.format(L.NEWS_CHAT, unseen), 0.35, 0.82, 0.35) end
    GameTooltip:Show()
  end)
  button:SetScript("OnLeave", function() if GameTooltip then GameTooltip:Hide() end end)
end

--- Montre ou cache le bouton de la minimap, et retient le choix.
function UI.SetMinimapButton(on)
  ns.db.settings.minimapButton = on and true or false
  if type(Minimap) ~= "table" then return end
  if on then
    if not minimapButton then buildMinimapButton() end
    placeMinimapButton()
    minimapButton:Show()
  elseif minimapButton then
    minimapButton:Hide()
  end
end

-- --- dialogues ---------------------------------------------------------------------------------------

-- Fenêtre de dialogue propre à l'addon : une seule, réutilisée, une question à la fois (les suivantes attendent).
-- On ne passe pas par les dialogues du jeu (StaticPopup) : un addon qui les affiche ou y écrit (`dialog.data`) les
-- contamine, et le jeu refuse ensuite ses propres actions protégées depuis ces mêmes fenêtres (vu en jeu :
-- ADDON_ACTION_BLOCKED sur CancelLogout(), la déconnexion ne s'annulait plus). Pas de fermeture par Échap : chaque
-- dialogue a son bouton « plus tard ».
-- Une définition : { button1, button2, button3, OnAccept = fn(dialog, data), OnAlt = fn(dialog, data) } ;
-- bouton 1 = OnAccept, bouton 2 = fermer, bouton 3 = OnAlt. `reload = true` : le bouton 1 recharge l'interface
-- (UI.MakeReloadButton), après `OnReload(dialog, data)` s'il y en a un.
UI.Dialogs = {}
local dialogFrame = nil
local dialogQueue = {}

local function showNextDialog()
  local f = dialogFrame
  if not f or f:IsShown() then return end
  local request = table.remove(dialogQueue, 1)
  if not request then return end
  local def = UI.Dialogs[request.which]
  f.which, f.data, f.message = request.which, request.data, request.text
  f.text:SetText(request.text)
  f:SetHeight(math.max(166, f.text:GetStringHeight() + 84))
  local dismiss = type(request.data) == "table" and request.data.dismissLabel or def.button2
  local labels, shown = { def.button1, dismiss, def.button3 }, {}
  for i, button in ipairs(f.buttons) do
    if labels[i] then
      button:SetText(labels[i])
      button:Show()
      shown[#shown + 1] = button
    else
      button:Hide()
    end
  end
  local width, gap = 142, 8
  local total = #shown * width + (#shown - 1) * gap
  for i, button in ipairs(shown) do
    button:ClearAllPoints()
    button:SetPoint("BOTTOMLEFT", f, "BOTTOM", -total / 2 + (i - 1) * (width + gap), 16)
  end
  f:Show()
end

local function buildDialog()
  local f = CreateFrame("Frame", "WoWForeverGuildeDialog", UIParent, "BackdropTemplate")
  f:SetSize(480, 176)
  f:SetPoint("TOP", UIParent, "TOP", 0, -140)
  f:SetFrameStrata("FULLSCREEN_DIALOG")
  f:EnableMouse(true)
  surface(f, SURFACE, BRASS, 2)
  f.text = f:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
  f.text:SetPoint("TOP", 0, -20)
  f.text:SetWidth(432)
  f.text:SetJustifyH("CENTER")
  f.buttons = {}
  for i = 1, 3 do
    local button = makeButton(f, "", 142, i == 1 and "primary" or "normal")
    button:SetScript("OnClick", function()
      local def, data = UI.Dialogs[f.which], f.data
      -- Le clic est arrivé jusqu'ici : le bouton sécurisé n'était pas posé (combat). Le dialogue reste.
      if i == 1 and def and def.reload then UI.ReloadBlocked() return end
      f:Hide()
      local handler = def and ((i == 1 and def.OnAccept) or (i == 2 and def.OnDismiss) or (i == 3 and def.OnAlt)) or nil
      if handler then ns.Safe("ui.dialog", handler, f, data) end
      showNextDialog()
    end)
    f.buttons[i] = button
  end
  UI.MakeReloadButton(f.buttons[1], function()
    local def = UI.Dialogs[f.which]
    if def and def.OnReload then def.OnReload(f, f.data) end
  end, function()
    local def = UI.Dialogs[f.which]
    return def ~= nil and def.reload == true
  end)
  f:SetScript("OnHide", hideReloadCover)
  f:Hide()
  return f
end

--- Pose la question `which` (une clé de UI.Dialogs) avec ce texte ; `data` revient aux fonctions des boutons.
function UI.ShowDialog(which, text, data)
  if not UI.Dialogs[which] then return false end
  dialogFrame = dialogFrame or buildDialog()
  -- La même question déjà posée (affichée ou en attente) n'est pas empilée une seconde fois.
  if dialogFrame:IsShown() and dialogFrame.which == which then return false end
  for _, request in ipairs(dialogQueue) do
    if request.which == which then return false end
  end
  dialogQueue[#dialogQueue + 1] = { which = which, text = text, data = data }
  showNextDialog()
  return true
end

UI.Dialogs.WFG_TRANSFER = {
  button1 = L.TRANSFER_YES,
  button2 = L.TRANSFER_NO,
  OnAccept = function(self, data)
    ns.Store.Merge(data.entry, data.candidate)
    ns.Print(L.TRANSFER_DONE)
  end,
}

function UI.AskTransfer(entry, candidate)
  local class = ns.ClassLabel(candidate.class) -- le nom de la classe (« Chaman »), pas son jeton (« SHAMAN »)
  local text = string.format(L.TRANSFER_TEXT, UnitName("player") or "?", candidate.name or "?", class ~= "" and class or "?", candidate.level or 0)
  UI.ShowDialog("WFG_TRANSFER", text, { entry = entry, candidate = candidate })
end

UI.Dialogs.WFG_RELOAD = {
  button1 = L.RELOAD_YES,
  button2 = L.RELOAD_LATER,
  button3 = L.RELOAD_NEVER,
  reload = true,
  OnAlt = function() ns.db.settings.reloadReminder = false end,
}

function UI.SuggestReload(unsaved)
  UI.ShowDialog("WFG_RELOAD", string.format(L.RELOAD_TEXT, duration(unsaved)))
end

UI.Dialogs.WFG_UPGRADE = {
  button1 = L.UPGRADE_YES,
  button2 = L.UPGRADE_LATER,
  reload = true,
  OnReload = function(self, version) ns.UpgradeAccepted(version) end,
}

--- Un guildien a une version plus récente de l'addon : proposer le /reload (le compagnon a déjà copié les fichiers).
function UI.SuggestUpgrade(version)
  UI.ShowDialog("WFG_UPGRADE", string.format(L.UPGRADE_TEXT, version, tostring(ns.VERSION)), version)
end

function UI.OnLogin(entry)
  ns.Print(L.WELCOME, entry.name or UnitName("player") or "", dateText(entry.counting_since))
  local recent = 0
  for _, e in ipairs((ns.db and ns.db.errors) or {}) do
    if (e.t or 0) >= ns.now() - 86400 then recent = recent + 1 end
  end
  if recent > 0 then ns.Print(L.ERRORS_RECENT, recent) end
  local unseen = UI.NewsUnseen()
  if unseen then ns.Print(L.NEWS_CHAT, unseen) end
  ns.Safe("ui.minimap", UI.SetMinimapButton, ns.db.settings.minimapButton)
end

-- --- voix : séries de kills et primes encaissées ------------------------------------------------------------
--
-- Fichiers du dossier Sounds de l'addon (ns.Data.VOICES). Une voix coupe la précédente encore en cours : deux
-- kills coup sur coup ne se superposent pas.

local lastVoice = nil -- /mf api : dernier fichier demandé au jeu et sa réponse
local lastVoiceAt, lastVoiceHandle = nil, nil

--- Joue une voix (clé de ns.Data.VOICES) ; vrai si le jeu l'a lue (faux : fichier absent, client sans lecteur).
function UI.PlayVoice(key)
  local file = ns.Data.VOICES[key]
  if not file then return false end
  if type(PlaySoundFile) ~= "function" then
    lastVoice = file .. " : ce client ne lit pas de fichier son"
    return false
  end
  if lastVoiceHandle and type(StopSound) == "function" then pcall(StopSound, lastVoiceHandle) end
  local ok, played, handle = pcall(PlaySoundFile, ns.Data.SOUNDS_DIR .. file, "Master")
  played = ok and played and true or false
  lastVoiceHandle = played and handle or nil
  if played then lastVoiceAt = ns.now() end
  lastVoice = file .. (played and " : joué" or " : pas joué (fichier absent de Sounds\\, ou jeu pas relancé depuis son ajout)")
  return played
end

--- Une voix vient-elle de partir (moins de VOICE_OVERLAP s) ?
function UI.VoiceJustPlayed()
  return lastVoiceAt ~= nil and ns.now() - lastVoiceAt < ns.Data.VOICE_OVERLAP
end

function UI.VoiceSource()
  return lastVoice or "aucune voix demandée cette session"
end

-- --- annonces : les cadres sont réutilisés et ne capturent jamais la souris -----------------------------
-- Même fichier que les fenêtres pour qu'une mise à jour en jeu fonctionne dès le /reload.
do
  local seconds = ns.Data.NOTICE_SECONDS
  local function prefs() return ns.db.settings.notices end
  local function clock() return GetTime and GetTime() or ns.now() end
  local function fighting() return InCombatLockdown and InCombatLockdown() end
  local function compact() return prefs().compact and fighting() end

  local coral, green, blue = { 1, .66, .53 }, { .56, .92, .72 }, { .57, .84, 1 }
  local red, paper = { 1, .51, .40 }, { 1, .96, .85 }
  -- Pictogramme, couleur, priorité, haut fait. Une victoire ne prend jamais la place d'une alerte.
  local kinds = {
    death  = { "wanted", coral, 1 },
    pvp    = { "wanted", coral, 2 },
    kill   = { "swords", green, 0 },
    seen   = { "bounties", GOLD, 5 },
    bounty = { "bounties", GOLD, 2 },
    big    = { "bounties", GOLD, 3, true },
    level  = { "up", blue, 1 },
    max    = { "star", GOLD, 4, true },
    streak = { "flame", red, 0, true },
    sos    = { "horn", red, 6 },
  }
  local function title(text)
    return (text:gsub("|T.-|t", ""):gsub("^%s+", ""):gsub("%s+$", ""))
  end

  Notices.Title = title
  local function plate(name)
    local f = CreateFrame("Frame", name, UIParent, "BackdropTemplate")
    f:SetFrameStrata("HIGH")
    f:EnableMouse(false)
    f:Hide()
    surface(f)
    f.header = label(f, "", 0, 0, 1, "GameFontNormalSmall", nil, true)
    f.text = label(f, "", 0, 0, 1, "GameFontNormalHuge", nil, true)
    f.text:SetShadowOffset(1, -1)
    f.footer = label(f, "", 0, 0, 1, "GameFontHighlightSmall", nil, true)
    f.reward = label(f, "", 0, 0, 1, "GameFontNormal", nil, true)
    f.pin = icon(f, "pin", 0, 0, 13)
    f.symbol = icon(f, "star", 0, 0, 34)
    local _
    f.font, _, f.flags = f.text:GetFont()
    f.headingFont, _, f.headingFlags = f.header:GetFont()
    return f
  end

  local function at(region, x, y)
    region:ClearAllPoints()
    region:SetPoint("TOPLEFT", x, -y)
  end

  -- Les décors sont dessinés avec les textures de l'addon et des filets unis, sans dépendance externe.
  local function stripe(f, key, x, y, w, h, color, rotation)
    local t = f.ornaments[key]
    if not t then
      t = f:CreateTexture(nil, "BORDER", nil, math.min(7, key))
      t:SetTexture(WHITE)
      f.ornaments[key] = t
    end
    at(t, x, y)
    t:SetSize(w, h)
    t:SetVertexColor(unpack(color))
    if t.SetRotation then t:SetRotation(rotation or 0) end
    t:Show()
  end

  local function decorate(f, mode, tint, w, h, inset)
    f.ornaments = f.ornaments or {}
    for _, t in pairs(f.ornaments) do t:Hide() end
    local diamond = math.pi / 4
    local cloth = { tint[1] * .31, tint[2] * .24, tint[3] * .24 }
    if mode == "banner" then
      -- Fanion à pointe bordée d'or, deux rivets et un filet intérieur.
      stripe(f, 1, 4, 4, w - 8, 1, BORDER)
      stripe(f, 2, 4, h - 5, w - 8, 1, BORDER)
      stripe(f, 3, 25, h - 35, 38, 38, GOLD, diamond)
      stripe(f, 4, 17, -4, 54, h - 12, GOLD)
      stripe(f, 5, 27, h - 33, 34, 34, cloth, diamond)
      stripe(f, 6, 19, -2, 50, h - 12, cloth)
      stripe(f, 7, 41, 9, 6, 6, GOLD, diamond)
      stripe(f, 8, 41, h - 17, 6, 6, GOLD, diamond)
      stripe(f, 9, -3, h / 2 - 3, 6, 6, GOLD, diamond)
      stripe(f, 10, w - 3, h / 2 - 3, 6, 6, GOLD, diamond)
      if f.header.GetStringWidth then
        local start = inset + f.header:GetStringWidth() + 12
        local stop = w - 20 - (f.reward:IsShown() and (f.reward:GetStringWidth() + 12) or 0)
        if stop > start + 12 then stripe(f, 11, start, 21, stop - start, 1, BORDER) end
      end
      f.symbol:SetSize(34, 34)
      at(f.symbol, 27, h / 2 - 20)
    elseif mode == "feat" then
      local mid = w / 2
      stripe(f, 1, mid - 152, 0, 304, 2, GOLD)
      stripe(f, 2, mid - 96, 6, 192, 1, BRASS)
      stripe(f, 3, mid - 80, -3, 7, 7, GOLD, diamond)
      stripe(f, 4, mid + 73, -3, 7, 7, GOLD, diamond)
      stripe(f, 5, mid - 22, -22, 44, 44, GOLD, diamond)
      stripe(f, 6, mid - 20, -20, 40, 40, INSET, diamond)
      stripe(f, 7, mid - 17, -17, 34, 34, cloth, diamond)
      stripe(f, 8, mid - 4, h - 5, 8, 8, GOLD, diamond)
      f.symbol:SetSize(32, 32)
      at(f.symbol, mid - 16, -16)
    else
      stripe(f, 1, 0, 0, 3, h, tint)
      local size = inset - 21
      f.symbol:SetSize(size, size)
      at(f.symbol, 12, (h - size) / 2)
    end
  end

  local function write(field, value, x, y, width, color, align)
    if not value or value == "" then field:SetText("") field:Hide() return 0 end
    field:ClearAllPoints()
    field:SetPoint("TOPLEFT", x, -y)
    field:SetWidth(width)
    field:SetJustifyH(align or "LEFT")
    field:SetTextColor(unpack(color))
    field:SetText(value)
    field:Show()
    return math.ceil(field:GetStringHeight())
  end

  local function paint(f, item, mode, combined)
    local style = kinds[item.kind]
    local feat, banner, small = mode == "feat", mode == "banner", mode == "small"
    local wide = banner or feat
    local w = feat and 554 or banner and 520 or mode == "strip" and 440 or 342
    local x = feat and 22 or banner and 87 or small and 38 or 47
    local width = w - x - (feat and x or wide and 18 or 12)
    local y = feat and 32 or banner and 14 or small and 8 or 10
    local align = feat and "CENTER" or "LEFT"
    local tint = style[2]
    local bg = item.kind == "sos" and { .20, .073, .072 } or INSET
    f:SetBackdropColor(bg[1], bg[2], bg[3], prefs().opacity / 100)
    f:SetBackdropBorderColor(unpack(item.kind == "sos" and red or wide and BRASS or BORDER))
    UI.SetIcon(f.symbol, style[1], tint)
    if f.headingFont then f.header:SetFont(f.headingFont, feat and 23 or 12, f.headingFlags) end
    if f.font then
      local size = feat and item.kind == "max" and 24 or wide and 19 or small and 13 or 15
      f.text:SetFont(f.font, size, f.flags)
    end
    local header = not small and item.header
    local reward = item.reward
    local split = banner and reward and #reward <= 34 and #item.header <= 24
    local hh = write(f.header, header, x, y, split and width * .48 or width, tint, align)
    if split then
      local rh = write(f.reward, reward, x + width * .49, y, width * .51, GOLD, "RIGHT")
      hh = math.max(hh, rh)
    else
      f.reward:Hide()
    end
    if hh > 0 then y = y + hh + (wide and 6 or 3) end
    local body = combined or (wide and item.text or small and item.summary or item.short or item.text)
    y = y + write(f.text, body, x, y, width, paper, align)
    if not split and reward then y = y + 4 + write(f.reward, reward, x, y + 4, width, GOLD, align) end
    local footer = not small and item.footer
    local pin = footer and footer ~= "" and UI.HasArt and not feat
    if pin then at(f.pin, x, y + 5) f.pin:Show() else f.pin:Hide() end
    local indent = pin and 17 or 0
    local fh = write(f.footer, footer, x + indent, y + 5, width - indent, SOFT, align)
    if fh > 0 then y = y + fh + 5 end
    local h = math.max(banner and 92 or feat and 106 or 35, y + (wide and 15 or 9))
    f.mode, f.w, f.h = mode, w, h
    f:SetSize(w, h)
    decorate(f, mode, tint, w, h, x)
  end

  -- Le temps appartient à l'événement, pas au cadre. Une correction ou un changement de place
  -- conserve l'échéance initiale et ne rejoue ni le son ni le fondu d'entrée.
  local live, trial = { feed = {} }, nil
  local frames, feedFrames, log = {}, {}, {}
  local function trace(action, item)
    local text = (item.label or item.header):gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", ""):gsub("|T.-|t", "")
    log[#log + 1] = { t = ns.now(), action = action, text = ns.Cut(text, 60) }
    if #log > 8 then table.remove(log, 1) end
    ns.Trace("popup %s : %s", action, text)
  end

  function UI.ToastSource()
    if #log == 0 then return "aucun popup cette session" end
    local parts = {}
    for i, e in ipairs(log) do
      parts[i] = string.format("il y a %d s %s « %s »", ns.now() - e.t, e.action, e.text)
    end
    return table.concat(parts, " ; ") .. string.format(" · fil : %d", #live.feed)
  end

  local function fade(f)
    local now, item = clock(), f.item
    local alpha = math.min(1, (now - item.start) / .2, (item.stop - now) / .45)
    f:SetAlpha(math.max(0, alpha))
  end

  local function show(pool, id, name, item, mode, combined)
    local f = pool[id]
    if not item then
      if f then f:Hide() f:SetScript("OnUpdate", nil) f.item = nil end
      return
    end
    if not f then f = plate(name) pool[id] = f end
    f:SetFrameStrata(trial and "FULLSCREEN_DIALOG" or "HIGH")
    f.item = item
    paint(f, item, mode, combined)
    if prefs().animate then
      fade(f)
      f:SetScript("OnUpdate", fade)
    else
      f:SetScript("OnUpdate", nil)
      f:SetAlpha(1)
    end
    f:Show()
    return f
  end

  -- Les deux positions sont des fractions de la surface disponible. Les groupes restent à l'écran
  -- quand on change de résolution, d'échelle ou lorsqu'une phrase prend une ligne supplémentaire.
  local function bounds()
    return UIParent:GetWidth(), UIParent:GetHeight()
  end
  local function clamp(n, lo, hi) return math.max(lo, math.min(n, hi)) end
  local function origin(slot, w, h)
    local sw, sh = bounds()
    local point = prefs()[slot]
    local x, y
    if type(point) == "table" then
      x, y = (tonumber(point.x) or .5) * (sw - w), (tonumber(point.y) or .1) * (sh - h)
    elseif slot == "main" then
      x, y = (sw - w) * .5, sh * .09
    else
      x, y = sw - w - 26, math.max(182, sh * .20)
    end
    return clamp(x, 6, sw - w - 6), clamp(y, 6, sh - h - 6)
  end

  local function sizeOf(group)
    local w, h = 0, 0
    for i, f in ipairs(group) do
      w, h = math.max(w, f.w), h + f.h + (i > 1 and 7 or 0)
    end
    return w, h
  end

  local function position(group, x, y, w, scale, right)
    for _, f in ipairs(group) do
      f:SetScale(scale)
      f:ClearAllPoints()
      local dx = (w - f.w) * (right and 1 or .5)
      f:SetPoint("TOPLEFT", UIParent, "TOPLEFT", x / scale + dx, -y / scale)
      y = y + (f.h + 7) * scale
    end
  end

  local function layout(center, side)
    local sw, sh = bounds()
    local w, h = sizeOf(center)
    local fw, fh = sizeOf(side)
    local scale = math.min(prefs().scale / 100, (sw - 18) / math.max(1, w, fw), (sh - 20) / math.max(1, h, fh))
    local x, y = origin("main", w * scale, h * scale)
    local fx, fy = origin("side", fw * scale, fh * scale)
    if w > 0 and fw > 0 and x < fx + fw * scale + 8 and fx < x + w * scale + 8
      and fy < y + h * scale + 12 and y < fy + fh * scale + 12 then
      scale = math.min(scale, (sh - 24) / (h + fh))
      x, y = origin("main", w * scale, h * scale)
      fx = origin("side", fw * scale, fh * scale)
      if y >= fh * scale + 18 and y + (h + fh) * scale + 18 > sh then
        fy = y - fh * scale - 12
      else
        y = math.min(y, sh - (h + fh) * scale - 18)
        fy = y + h * scale + 12
      end
    end
    position(center, x, y, w, scale, false)
    position(side, fx, fy, fw, scale, true)
  end

  -- Un SOS peut coïncider avec la victoire et la série d'un même chasseur.
  -- Ne réunir les deux lignes que si la victime et au moins un participant concordent.
  local function sameKill(streak, item)
    if item.kind ~= "kill" or not streak.victim or streak.victim == "" or item.victim ~= streak.victim then return false end
    for _, hunter in ipairs(streak.hunters) do
      for _, other in ipairs(item.hunters) do if hunter.name == other.name then return true end end
    end
    return false
  end

  local function render()
    local state = trial or live
    local center, side = {}, {}
    local main, sos, streak = state.main, state.sos, state.streak
    if sos then
      center[1] = show(frames, "sos", "WoWForeverGuildeAlert", sos, "banner")
    else
      show(frames, "sos")
    end
    local reduce = main and (sos or compact() and kinds[main.kind][3] < kinds.max[3])
    -- Le niveau 60 joue son animation une seule fois, y compris en aperçu silencieux.
    if not main or main.kind ~= "max" or reduce or not prefs().animate then
      Notices.StopAnimation()
    elseif not main.animated then
      main.animated = true
      UI.ShowLevelMaxAnim(trial ~= nil)
    end
    local mode = main and (kinds[main.kind][4] and "feat" or "banner")
    if main and not reduce then
      center[1] = show(frames, "main", "WoWForeverGuildeDeath", main, mode)
    else
      show(frames, "main")
    end
    -- La dernière victoire occupe la bannière libre, même en combat. Les précédentes
    -- gardent leur place dans le fil et leur échéance initiale.
    local first = 1
    local latest = state.feed[1]
    if #center == 0 and latest and latest.kind == "kill" then
      center[1] = show(feedFrames, 1, "WoWForeverGuildeFeed1", latest, "banner")
      first = 2
    end
    local joined
    if streak then
      local big = #center == 0 and not compact()
      if sos then
        for _, row in ipairs(state.feed) do
          if sameKill(streak, row) then joined = row break end
        end
      end
      local f = show(frames, "streak", "WoWForeverGuildeStreak", streak, big and "feat" or "strip",
        joined and joined.short)
      f.title, f.names = f.header, f.text
      center[#center + 1] = f
    else
      show(frames, "streak")
    end
    local rows = {}
    if reduce then rows[1] = main end
    for i = first, #state.feed do
      local item = state.feed[i]
      if item ~= joined then rows[#rows + 1] = item end
    end
    for i = first, ns.Data.NOTICE_ROWS do
      local item = rows[i - first + 1]
      local f = show(feedFrames, i, "WoWForeverGuildeFeed" .. i, item, (i == 1 or item == main) and "feed" or "small")
      if f then side[#side + 1] = f end
    end
    layout(center, side)
  end

  local function cancelTrial()
    if trial and trial.timer then trial.timer:Cancel() end
    trial = nil
  end

  local function remove(item)
    if not item then return end
    if item.timer then item.timer:Cancel() end
    for _, slot in ipairs({ "main", "streak", "sos" }) do
      if live[slot] == item then live[slot] = nil return end
    end
    for i, old in ipairs(live.feed) do
      if item == old then table.remove(live.feed, i) return end
    end
  end

  local function feed(item)
    table.insert(live.feed, 1, item)
    if #live.feed > ns.Data.NOTICE_ROWS then
      local last = live.feed[#live.feed]
      trace("sorti du fil", last)
      remove(last)
    end
  end

  local function lookup(key)
    if not key then return end
    if live.main and live.main.key == key then return live.main end
    for _, item in ipairs(live.feed) do if item.key == key then return item end end
  end

  function UI.ToastPending(key) return lookup(key) ~= nil end

  local function start(item)
    item.start = clock()
    local duration = seconds[item.kind] * prefs().duration / 100
    item.stop = item.start + duration
    item.timer = C_Timer.NewTimer(duration, function()
      remove(item)
      render()
    end)
  end

  -- La clé stable du collecteur permet de compléter le nom ou les chasseurs au même endroit.
  -- Une prime en vue devance toute annonce ordinaire. Le SOS dispose de son propre emplacement.
  function Notices.Push(item, updateOnly)
    local old = item.kind == "streak" and updateOnly and live.streak or lookup(item.key)
    if not old and updateOnly then return end
    cancelTrial()
    if old then
      local changed = old.kind ~= item.kind
      for k in pairs(old) do
        if k ~= "timer" and k ~= "start" and k ~= "stop" then old[k] = nil end
      end
      for k, v in pairs(item) do old[k] = v end
      if changed then old.timer:Cancel() start(old) end
      trace("corrigé sur place", old)
      render()
      if not changed then return end
    else
      start(item)
      if item.kind == "sos" or item.kind == "streak" then
        remove(live[item.kind])
        live[item.kind] = item
      elseif item.kind == "kill" or (live.main and kinds[live.main.kind][3] > kinds[item.kind][3]) then
        feed(item)
      else
        if live.main then feed(live.main) end
        live.main = item
      end
      trace("affiché", item)
      render()
    end
    if item.beep and PlaySound and SOUNDKIT and SOUNDKIT.RAID_WARNING then PlaySound(SOUNDKIT.RAID_WARNING, "Master") end
  end

  function UI.HideAlert()
    remove(live.sos)
    render()
  end

  function UI.ShowAlert(peer, text)
    local _, count = ns.Positions.LatestAlert(peer.map)
    local place = ns.Positions.Where(peer)
    Notices.Push({ kind = "sos", header = L.SOS_TITLE .. (count > 1 and string.format(L.SOS_OTHERS, count - 1) or ""),
      text = text, footer = place ~= "" and place or L.WHERE_UNKNOWN, beep = true })
  end

  function UI.ShowSeen(id, text, place, reward, description)
    Notices.Push({ kind = "seen", key = "seen:" .. id, header = title(L.BOUNTY_SEEN_HEADER),
      text = text, footer = place, reward = reward, label = description, beep = ns.db.settings.soundDeaths })
  end

  -- Essais isolés : aucun appel aux collecteurs, aux voix, au chat ou à l'historique.
  local samples = {
    { kind = "pvp", header = L.NOTICE_PVP, text = "Aelwen a tenté un truc. Korrak a dit non.",
      short = "Korrak a tué Aelwen", reward = "Wanted · 8 points sur Korrak", footer = "Mage · Niv. 54 · Vallée de Strangleronce" },
    { kind = "death", header = title(L.DEATH_HEADER), text = "Aelwen vient de perdre un 1v1 contre une chute. Respect.",
      short = "Aelwen · Chute", footer = "Mage · Niv. 54 · Mille pointes" },
    { kind = "kill", header = title(L.KILL_HEADER), text = "Korrak a croisé Thoran et Lyss. Mauvaise idée.",
      short = "Thoran et Lyss ont vaincu Korrak", footer = "Vallée de Strangleronce" },
    { kind = "seen", header = title(L.BOUNTY_SEEN_HEADER), reward = "50 po par kill",
      text = "Korrak repéré par Lyss", footer = "Féralas · Camp Mojache" },
    { kind = "bounty", header = title(L.BOUNTY_HEADER), text = "Thoran rappelle à Korrak que la guilde a de la mémoire.",
      short = "Thoran a vaincu Korrak", reward = "2 points Wanted", footer = "Féralas" },
    { kind = "big", header = L.NOTICE_BIG, text = "Thoran vient d’encaisser la prime sur Korrak. Justice est faite.",
      reward = "8 points Wanted", footer = "Féralas" },
    { kind = "level", header = title(L.LEVEL_HEADER), text = "Ding ! Aelwen passe niveau 55.", footer = "Mage · Berceau-de-l’Hiver" },
    { kind = "max", header = L.NOTICE_MAX, text = "Aelwen te rickroll en passant level 60, GG !", footer = "Mage · Maleterres de l’Est" },
    { kind = "streak", header = L.STREAK_triple, text = "Thoran et Lyss" },
    { kind = "sos", header = L.SOS_TITLE, text = "Aelwen se fait attaquer par Fenrik", footer = "Féralas · Camp Mojache" },
    { kind = "rush", header = L.NOTICE_RUSH },
  }
  local function example(index)
    local item = {}
    for k, v in pairs(samples[index]) do
      if k == "text" or k == "short" then
        v = v:gsub("Aelwen", ns.ClassColored("Aelwen", "MAGE")):gsub("Lyss", ns.ClassColored("Lyss", "ROGUE"))
          :gsub("Thoran", ns.ClassColored("Thoran", "HUNTER")):gsub("Korrak", "|cffffae98Korrak|r")
      end
      item[k] = v
    end
    item.start = clock()
    item.stop = item.start + seconds[item.kind] * prefs().duration / 100
    return item
  end
  local function test(index)
    if live.sos or live.main or live.streak or #live.feed > 0 then ns.Print(L.NOTICE_BUSY) return end
    cancelTrial()
    trial = { feed = {} }
    local kind = samples[index].kind
    if kind == "sos" or kind == "rush" then trial.sos = example(10) end
    if kind == "streak" or kind == "rush" then trial.streak = example(9) end
    if kind == "kill" then
      trial.feed[1] = example(index)
    elseif kind == "rush" then
      trial.streak.text = example(3).short
    elseif not trial.sos and not trial.streak then
      trial.main = example(index)
    end
    local duration = (seconds[kind] or seconds.sos) * prefs().duration / 100
    trial.timer = C_Timer.NewTimer(duration, function() trial = nil render() end)
    render()
  end

  local editor
  local function openEditor()
    if fighting() then ns.Print(L.NOTICE_LOCKED) return end
    cancelTrial()
    render()
    if not editor then
      editor = CreateFrame("Frame", "WoWForeverGuildeNoticeEditor", UIParent, "BackdropTemplate")
      editor:SetSize(466, 50)
      editor:SetPoint("BOTTOM", 0, 72)
      editor:SetFrameStrata("DIALOG")
      surface(editor, SURFACE, BRASS)
      label(editor, L.NOTICE_DRAG, 12, 16, 329, "GameFontHighlightSmall")
      editor.done = makeButton(editor, L.NOTICE_DONE, 99, "primary")
      editor.done:SetPoint("RIGHT", -10, 0)
      editor.done:SetScript("OnClick", function() editor:Hide() end)
      tinsert(UISpecialFrames, "WoWForeverGuildeNoticeEditor")
      for _, spec in ipairs({ { "main", L.NOTICE_MAIN, 520, 96 }, { "side", L.NOTICE_FEED, 342, 84 } }) do
        local slot, name, w, h = unpack(spec)
        local f = CreateFrame("Frame", nil, editor, "BackdropTemplate")
        editor[slot] = f
        surface(f, INSET, GOLD)
        f:SetSize(w, h)
        f:SetMovable(true)
        f:SetClampedToScreen(true)
        f:EnableMouse(true)
        f:RegisterForDrag("LeftButton")
        label(f, name, 12, h / 2 - 8, w - 24, "GameFontNormal", "CENTER")
        f:SetScript("OnDragStart", f.StartMoving)
        f:SetScript("OnDragStop", function(self)
          self:StopMovingOrSizing()
          local sw, sh = bounds()
          local scale = prefs().scale / 100
          local x, y = self:GetLeft() * scale, sh - self:GetTop() * scale
          prefs()[slot] = { x = clamp(x / math.max(1, sw - w * scale), 0, 1),
                            y = clamp(y / math.max(1, sh - h * scale), 0, 1) }
          render()
        end)
        f.place = function()
          local scale = prefs().scale / 100
          local x, y = origin(slot, w * scale, h * scale)
          f:SetScale(scale)
          f:ClearAllPoints()
          f:SetPoint("TOPLEFT", UIParent, "TOPLEFT", x / scale, -y / scale)
          f:Show()
        end
      end
      editor:SetScript("OnHide", function()
        editor.main:StopMovingOrSizing()
        editor.side:StopMovingOrSizing()
        if not fighting() then UI.OpenAnnouncements() end
      end)
    end
    window:Hide()
    editor:Show()
    editor.main.place()
    editor.side.place()
  end

  function Notices.BuildSettings(panel)
    local g = CreateFrame("Frame", nil, panel)
    g:SetAllPoints(panel)
    local function button(text, width, x, y, click, style)
      local b = makeButton(g, text, width, style)
      b:SetPoint("TOPLEFT", x, -y)
      b:SetScript("OnClick", click)
      return b
    end
    local function step(key, caption, y, delta, lo, hi)
      label(g, caption, 22, y + 7, 168, "GameFontHighlight")
      local value = label(g, "", 224, y + 7, 71, "GameFontNormal", "CENTER")
      local function change(n)
        prefs()[key] = clamp(prefs()[key] + n, lo, hi)
        g.refresh()
        if trial then test(g.index) else render() end
      end
      g[key] = { text = value,
        minus = button("−", 28, 196, y, function() change(-delta) end),
        plus = button("+", 28, 295, y, function() change(delta) end) }
    end
    step("scale", L.NOTICE_SCALE, 123, 5, 75, 150)
    step("opacity", L.NOTICE_OPACITY, 160, 5, 20, 100)
    step("duration", L.NOTICE_TIME, 197, 25, 50, 200)
    local function toggle(key, text, y)
      local c = makeCheck(g, text, function() return prefs()[key] end, function(on)
        prefs()[key] = on
        if trial and key == "animate" then test(g.index) else render() end
      end)
      c:SetPoint("TOPLEFT", 367, -y)
      c:SetHitRectInsets(0, -270, 0, 0)
      g[key] = c
    end
    toggle("compact", L.NOTICE_COMPACT, 124)
    toggle("animate", L.NOTICE_ANIMATE, 161)
    g.edit = button(L.NOTICE_MOVE, 288, 369, 197, openEditor)
    rect(g, 16, 239, 664, 1, BORDER)
    g.index = 1
    g.choice = label(g, "", 55, 261, 235, "GameFontNormal", "CENTER")
    local function selectSample(delta)
      g.index = (g.index + delta - 1) % #samples + 1
      g.refresh()
    end
    g.prev = button("<", 30, 22, 254, function() selectSample(-1) end)
    g.next = button(">", 30, 293, 254, function() selectSample(1) end)
    g.test = button(L.NOTICE_TEST, 288, 369, 254, function() test(g.index) end, "primary")
    label(g, L.NOTICE_HINT, 23, 294, 644, nil, nil, true)
    g.reset = button(L.NOTICE_RESET, 288, 369, 335, function()
      ns.db.settings.notices = { scale = 100, opacity = 95, duration = 100, animate = true, compact = true }
      cancelTrial()
      g.refresh()
      render()
    end)
    g.refresh = function()
      for _, key in ipairs({ "scale", "opacity", "duration" }) do g[key].text:SetText(prefs()[key] .. " %") end
      g.animate:SetChecked(prefs().animate)
      g.compact:SetChecked(prefs().compact)
      g.choice:SetText(samples[g.index].header)
    end
    g:Hide()
    return g
  end

  local listener = CreateFrame("Frame")
  listener:RegisterEvent("PLAYER_REGEN_DISABLED")
  listener:RegisterEvent("PLAYER_REGEN_ENABLED")
  listener:RegisterEvent("DISPLAY_SIZE_CHANGED")
  listener:RegisterEvent("UI_SCALE_CHANGED")
  listener:SetScript("OnEvent", function(_, event)
    if not ns.db then return end
    if event == "PLAYER_REGEN_DISABLED" and editor and editor:IsShown() then editor:Hide() end
    render()
  end)
end

--- Les transmissions et le journal gardent les phrases d'origine. Le fil utilise les noms structurés.
function UI.ShowDeath(info, phrase, wanted, quiet)
  local parts = {}
  if (info.level or 0) > 0 then parts[#parts + 1] = string.format(L.DEATH_LEVEL, info.level) end
  local class = ns.ClassLabel(info.class)
  if class ~= "" then parts[#parts + 1] = class end
  local place = (info.zone and info.zone ~= "") and info.zone or (info.sub or "")
  if place ~= "" then parts[#parts + 1] = place end
  local footer = table.concat(parts, " · ")
  local reward
  if wanted and ns.db.settings.wantedAlerts then
    local points, who = ns.Points(wanted.points), wanted.name or info.killer or "?"
    reward = string.format(L.NOTICE_WANTED, points, who)
    parts[#parts + 1] = string.format(L.DEATH_WANTED, points, who)
  elseif info.player then
    parts[#parts + 1] = L.DEATH_PVP
  end
  local key = "mort:" .. tostring(info.name)
  UI.Remember("death", key, phrase, table.concat(parts, " · "))
  if quiet then return end
  local player = ns.ClassColored(ns.DeathName(info), info.class)
  local killer = info.killer and info.killer ~= "" and info.killer or L.KILLER_UNKNOWN
  local short = info.player and string.format(L.NOTICE_KILL, ns.ClassColored(killer, info.kclass), player)
    or player .. " · " .. killer
  Notices.Push({ kind = info.player and "pvp" or "death", key = key,
    header = info.player and L.NOTICE_PVP or Notices.Title(L.DEATH_HEADER), text = phrase, short = short,
    footer = footer, reward = reward, beep = ns.db.settings.soundDeaths,
    label = string.format(L.DEATH_LOG, ns.DeathName(info), info.killer or "") })
end

--- Son d'une montée de niveau : au niveau maximum la voix `levelMax` du dossier Sounds, sinon, ou si
--- le fichier manque, le son de niveau du jeu.
function UI.PlayLevelSound(level)
  if (level or 0) >= ns.Data.MAX_LEVEL and UI.PlayVoice("levelMax") then return end
  if PlaySound then pcall(PlaySound, ns.Data.LEVEL_SOUND, "Master") end
end

-- Animation du niveau maximum (ns.Data.LEVEL_MAX_ANIM) : une planche d'images dont on fait défiler les cases par
-- SetTexCoord, en boucle, au centre de l'écran, sans prendre la souris.
local maxAnim

local function setAnimFrame(index)
  local a = ns.Data.LEVEL_MAX_ANIM
  local col, row = index % a.cols, math.floor(index / a.cols)
  -- Un demi-texel en retrait : le filtrage ne bave pas sur la case voisine.
  local left, top = (col * a.cell + 0.5) / a.sheet, (row * a.cell + 0.5) / a.sheet
  local right, bottom = ((col + 1) * a.cell - 0.5) / a.sheet, ((row + 1) * a.cell - 0.5) / a.sheet
  maxAnim.tex:SetTexCoord(left, right, top, bottom)
end

local function buildMaxAnim()
  local a = ns.Data.LEVEL_MAX_ANIM
  maxAnim = CreateFrame("Frame", "WoWForeverGuildeLevelMax", UIParent)
  maxAnim:SetSize(a.size, a.size)
  maxAnim:SetPoint("CENTER", 0, 0)
  maxAnim:EnableMouse(false)
  maxAnim.tex = maxAnim:CreateTexture(nil, "ARTWORK")
  maxAnim.tex:SetAllPoints()
  maxAnim:Hide()
  maxAnim:SetScript("OnUpdate", function(self, elapsed)
    self.elapsed = self.elapsed + elapsed
    local frame = math.floor(self.elapsed * a.fps) % a.frames
    if frame ~= self.frame then
      self.frame = frame
      setAnimFrame(frame)
    end
    -- Fondus d'entrée et de sortie calés sur ceux de la voix, puis on se cache.
    local left = a.seconds - self.elapsed
    if left <= 0 then self:Hide() return end
    self:SetAlpha(a.alpha * math.min(1, self.elapsed / a.fadeIn, left / a.fadeOut))
  end)
end

--- Joue l'animation du niveau maximum (repart du début si elle tourne déjà). Texture absente : rien.
function UI.ShowLevelMaxAnim(preview)
  if not maxAnim then buildMaxAnim() end
  maxAnim:SetFrameStrata(preview and "FULLSCREEN" or "MEDIUM")
  local ok, loaded = pcall(maxAnim.tex.SetTexture, maxAnim.tex, ns.Data.LEVEL_MAX_ANIM.texture)
  if not ok or loaded == false then
    maxAnim:Hide()
    ns.Trace("animation du niveau maximum : texture pas chargée (fichier absent, ou jeu pas relancé depuis son ajout)")
    return
  end
  maxAnim.elapsed, maxAnim.frame = 0, 0
  setAnimFrame(0)
  maxAnim:SetAlpha(0)
  maxAnim:Show()
end

function Notices.StopAnimation()
  if maxAnim then maxAnim:Hide() end
end

--- Montée de niveau d'un membre. Bleu, avec le son de niveau (case « Jouer un son… »). La phrase (Levels.Phrase) arrive prête ; le pied donne la classe
--- et le lieu. `quiet` : noté dans l'historique sans popup (réglage décoché, ou l'écho de ma propre montée) ;
--- `rehearsal` : le popup seul, rien dans l'historique (/mf niveau, ou ma propre montée, que son écho note) ;
--- `mine` : ma propre montée, sans le son de niveau du jeu, qu'il joue déjà (la voix du niveau maximum reste).
function UI.ShowLevel(info, phrase, quiet, rehearsal, mine)
  local parts = {}
  local class = ns.ClassLabel(info.class)
  if class ~= "" then parts[#parts + 1] = class end
  if info.zone and info.zone ~= "" then parts[#parts + 1] = info.zone end
  local footer, key = table.concat(parts, " · "), "niveau:" .. tostring(info.guid) .. ":" .. tostring(info.level)
  if not rehearsal then UI.Remember("level", key, phrase, footer) end
  if quiet then return end
  local max = (info.level or 0) >= ns.Data.MAX_LEVEL
  if ns.db.settings.soundLevels then
    if not mine then UI.PlayLevelSound(info.level) elseif max then UI.PlayVoice("levelMax") end
  end

  Notices.Push({ kind = max and "max" or "level", key = key, text = phrase, footer = footer,
    header = max and L.NOTICE_MAX or Notices.Title(L.LEVEL_HEADER),
    short = string.format(L.LEVEL_LOG, ns.ClassColored(ns.DeathName(info), info.class), info.level),
    label = string.format(L.LEVEL_LOG, ns.DeathName(info), info.level) })
end

function UI.ShowKill(victim, hunters, phrase, place, id, updateOnly, quiet, victimClass)
  place = place ~= "" and place or L.WHERE_UNKNOWN
  local key = "kill:" .. tostring(id or victim)
  UI.Remember("kill", key, phrase, place)
  if quiet then return end
  local names = ns.Wanted.HunterNames(hunters, true)
  local target = victimClass and victimClass ~= "" and ns.ClassColored(victim, victimClass) or victim
  local summary
  if #hunters > 2 then
    local first = hunters[1]
    for _, h in ipairs(hunters) do if h.name < first.name then first = h end end
    summary = string.format(L.NOTICE_TEAM, ns.ClassColored(first.name, first.class), #hunters - 1, target)
  end
  Notices.Push({ kind = "kill", key = key, header = Notices.Title(L.KILL_HEADER), text = phrase, footer = place,
    victim = victim, hunters = hunters, summary = summary,
    short = string.format(#hunters > 1 and L.NOTICE_KILLS or L.NOTICE_KILL, names, target),
    label = string.format(#hunters > 1 and L.KILL_LOG_PLURAL or L.KILL_LOG, ns.Wanted.HunterNames(hunters), victim, place) },
    updateOnly)
end

--- Prime encaissée : un recherché abattu par un membre (moi ou un autre). Or, son si les morts en ont un. La
--- phrase (Wanted.BountyPhrase) arrive prête ; le pied donne la prime et le lieu.
function UI.ShowBounty(entry, phrase, by, prime, place)
  place = place ~= "" and place or L.WHERE_UNKNOWN
  local label = string.format(L.BOUNTY_LOG, by, entry.name, ns.Points(prime), place)
  local footer = string.format(L.BOUNTY_FOOTER, ns.Points(prime), place)
  UI.Remember("bounty", nil, phrase, footer)
  -- La voix d'une prime (0.7.2), celle des grosses primes à partir de BOUNTY_BIG points ; sans elle (case décochée,
  -- fichier absent), le bip habituel. La série du même kill vient de parler : la prime reste muette.
  local s, beep = ns.db.settings, ns.db.settings.soundDeaths
  if s.soundStreaks then
    -- Petite prime : l'une de ses deux voix, tirée d'après la phrase (la même chez tous les guildiens, donc la
    -- même voix) ; si son fichier manque, l'autre.
    local voice = "bountyBig"
    if (prime or 0) < ns.Data.BOUNTY_BIG then voice = ns.Phrases.Pick({ "bounty", "bountyAlt" }, "bounty", phrase) end
    if UI.VoiceJustPlayed() or UI.PlayVoice(voice) or (voice == "bountyAlt" and UI.PlayVoice("bounty")) then
      beep = false
    end
  end

  Notices.Push({ kind = prime >= ns.Data.BOUNTY_BIG and "big" or "bounty",
    header = Notices.Title(L.BOUNTY_HEADER), text = phrase, footer = place, beep = beep, label = label,
    short = string.format(L.NOTICE_KILL, by, entry.name), reward = string.format(L.NOTICE_POINTS, ns.Points(prime)) })
end

function UI.StreakSource()
  return UI.VoiceSource()
end

function UI.ShowStreak(level, hunters, fresh, force, victim)
  if not level then return end
  local s = ns.db.settings
  if fresh and (s.soundStreaks or force) then UI.PlayVoice(level) end
  if not (s.showStreaks or force) then return end
  Notices.Push({ kind = "streak", header = L["STREAK_" .. level], text = ns.Wanted.HunterNames(hunters, true),
    hunters = hunters, victim = victim }, not fresh)
end
