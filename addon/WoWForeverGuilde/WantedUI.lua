-- Onglet « Wanted » de la fenêtre /mf (/mf wanted) : les têtes mises à prix, prime décroissante. Une ligne par
-- ennemi : nom coloré par classe, classe, prime, kills de la guilde (lot 2), dernière victime, lieu et âge ; survol :
-- la même infobulle que la tête de mort sur la carte.
local ADDON, ns = ...

local WantedUI = {}
ns.WantedUI = WantedUI
local L = ns.L

local UI = ns.UI
local HEIGHT = 48
local COLUMNS = {
  { L.COL_WANTED, 6, 186 }, { L.WANTED_POINTS, 196, 82 }, { L.COL_LAST, 281, 228 },
}
local frame
local rows = {}
local pending = false

local function line(entry)
  local parts = { L.ICON_SKULL .. " " .. ns.ClassColored(entry.name, entry.class) }
  local class = ns.ClassLabel(entry.class)
  if class ~= "" then parts[#parts + 1] = "|cff9a9a9a" .. class .. "|r" end
  parts[#parts + 1] = "|cffffd100" .. string.format(L.WANTED_PRIME, ns.Points(entry.points)) .. "|r"
  if (entry.kills or 0) > 0 then parts[#parts + 1] = "|cff9accff" .. string.format(L.WANTED_KILLED_BY_GUILD, entry.kills) .. "|r" end
  local last = entry.last
  if last then
    local place = ns.Wanted.Where(entry)
    place = place ~= "" and place or L.WHERE_UNKNOWN
    if last.kind == "kill" then
      parts[#parts + 1] = "|cff9ad19a" .. string.format(L.WANTED_LAST_KILL, ns.ClassColored(last.by or "?", last.byClass), place, ns.UI.Ago(last.t)) .. "|r"
    elseif last.kind == "seen" then
      parts[#parts + 1] = "|cffbcbcbc" .. string.format(L.WANTED_LAST_SEEN, ns.UI.Ago(last.t)) .. "|r"
    else
      parts[#parts + 1] = "|cffbcbcbc" .. string.format(L.WANTED_LAST, ns.ClassColored(last.victim or "?", last.victimClass), place, ns.UI.Ago(last.t)) .. "|r"
    end
  end
  return "  " .. table.concat(parts, " · ")
end

--- Les cellules d'un ennemi : nom, classe, prime, kills de la guilde, dernier fait connu et son âge.
local function cells(entry)
  local last, what, when = entry.last, "", ""
  if last then
    local place = ns.Wanted.Where(entry)
    place = place ~= "" and place or L.WHERE_UNKNOWN
    when = "|cffbcbcbc" .. ns.UI.Ago(last.t) .. "|r"
    if last.kind == "kill" then
      what = "|cff9ad19a" .. string.format(L.WANTED_CELL_KILL, ns.ClassColored(last.by or "?", last.byClass), place) .. "|r"
    elseif last.kind == "seen" then
      what = "|cffbcbcbc" .. string.format(L.WANTED_CELL_SEEN, place) .. "|r"
    else
      what = "|cffbcbcbc" .. string.format(L.WANTED_CELL_VICTIM, ns.ClassColored(last.victim or "?", last.victimClass), place) .. "|r"
    end
  end
  return {
    L.ICON_SKULL .. " " .. ns.ClassColored(entry.name, entry.class),
    "|cff9a9a9a" .. ns.ClassLabel(entry.class) .. "|r",
    "|cffffd100" .. ns.Points(entry.points) .. "|r",
    (entry.kills or 0) > 0 and ("|cff9accff" .. string.format(L.WANTED_CELL_KILLS, entry.kills) .. "|r") or "",
    what,
    when,
  }
end

local function row(i)
  local r = rows[i]
  if not r then
    r = UI.MakeRow(frame.content, COLUMNS, i, HEIGHT)
    r.cells[1]:SetPoint("TOPLEFT", 6, -7)
    r.cells[3]:SetPoint("TOPLEFT", 281, -7)
    r.class = UI.Label(r, "", 25, 26, 168)
    r.when = UI.Label(r, "", 281, 26, 228)
    if ns.BountiesUI then
      r.post = UI.MakeButton(r, L.WANTED_POST, 130)
      r.post:SetPoint("RIGHT", -3, 0)
      r.post:SetScript("OnClick", function()
        if r.entry then ns.BountiesUI.Prefill(r.entry.name, false) end
      end)
    end
    r:SetScript("OnEnter", function(self) if self.entry then ns.MapUI.ShowWantedTooltip(self.entry, self) end end)
    r:SetScript("OnLeave", function() if GameTooltip then GameTooltip:Hide() end end)
    rows[i] = r
  end
  return r
end

--- Lignes à afficher : { text, entry, cells }, prime décroissante. Exposé pour les tests.
function WantedUI.Lines()
  local list = ns.Wanted.Sorted()
  local lines = {}
  for _, entry in ipairs(list) do lines[#lines + 1] = { text = line(entry), entry = entry, cells = cells(entry) } end
  return lines
end

function WantedUI.Render()
  if not frame or not ns.UI.Shown("wanted") then return end
  local lines = WantedUI.Lines()
  for i, l in ipairs(lines) do
    local r = row(i)
    local c = l.cells
    r.cells[1]:SetText(c[1])
    r.cells[2]:SetText(c[3])
    r.cells[3]:SetText(c[5])
    r.class:SetText(c[2])
    r.when:SetText(c[6] .. (c[4] ~= "" and " · " .. L.COL_KILLED .. " " .. c[4] or ""))
    r.entry = l.entry
    r:Show()
  end
  for i = #lines + 1, #rows do
    rows[i]:Hide()
    rows[i].entry = nil
  end
  frame.count:SetText(string.format("%s (%d)", L.WANTED_BUTTON, #lines))
  frame.content:SetSize(UI.LIST_WIDTH, math.max(#lines, 1) * HEIGHT)
  if #lines == 0 then frame.empty:Show() else frame.empty:Hide() end
end

--- Rafraîchissement regroupé (une mort peut en suivre une autre).
function WantedUI.Refresh()
  if not frame or not ns.UI.Shown("wanted") or pending then return end
  pending = true
  C_Timer.After(ns.Data.ROSTER_REFRESH, function()
    pending = false
    ns.Safe("wanted.render", WantedUI.Render)
  end)
end

local function build(panel)
  frame = panel
  frame.count = UI.Label(frame, "", 16, 10, 655, "GameFontNormalLarge")
  frame.hint = UI.Label(frame, L.WANTED_DESC, 16, 41, 660, nil, nil, true)
  UI.MakeColumnHeaders(frame, COLUMNS, -73)
  UI.ScrollList(frame, 96, 55)
  frame.empty = UI.Label(frame, L.WANTED_EMPTY, 20, 110, 626, nil, nil, true)
  UI.Label(frame, L.WANTED_INFO, 16, 373, 653, nil, nil, true)
end

ns.UI.AddTab({
  key = "wanted", order = 2, label = L.WANTED_BUTTON, name = "WoWForeverGuildeWanted", build = build,
  show = WantedUI.Render, refresh = WantedUI.Render,
})

function WantedUI.Toggle()
  ns.UI.Toggle("wanted")
end

function WantedUI.Frame() return frame end -- tests
