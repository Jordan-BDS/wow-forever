-- Une ligne par autre membre connecté, enrichie par la position si elle est partagée.
local ADDON, ns = ...
local UI, L, Positions = ns.UI, ns.L, ns.Positions
local RosterUI = {}
ns.RosterUI = RosterUI

local COLUMNS = {
  { L.COL_NAME, 32, 165 }, { L.COL_LEVEL, 202, 32, "RIGHT" },
  { L.ROSTER_ZONE, 250, 158 }, { L.ROSTER_ACTIVITY, 420, 200 },
}
local CLASS_ICON = {
  MAGE = "ice", WARRIOR = "swords", DRUID = "leaf", HUNTER = "bow", WARLOCK = "flame",
  PRIEST = "star", SHAMAN = "up", PALADIN = "shield", ROGUE = "wanted",
}
local frame
local rows = {}
local pending, loading = false, false

local function isLooking(m)
  return m.peer and m.peer.lfg and m.peer.lfg ~= ""
end

local function activity(m)
  local p = m.peer
  if Positions.Alerting(p) then
    local attacker = p.alert.attacker ~= "" and p.alert.attacker or L.ATTACKER_UNKNOWN
    return "|cffff9781" .. L.ICON_SWORDS .. " " .. string.format(L.ALERT_SHORT, attacker) .. "|r"
  end
  if isLooking(m) then
    local text = UI.HasArt and p.lfg or string.format(L.LFG_SHORT, p.lfg)
    return "|cffffd480" .. text .. "|r"
  end
  if p and p.spec and p.spec ~= "" then return p.spec end
  return "|cffbbc9c7" .. L.ROSTER_ONLINE .. "|r"
end

function RosterUI.Lines()
  local myZone = (GetZoneText and GetZoneText()) or ""
  local settings = ns.db.settings
  local me = ns.char
  local lines, total, seeking = {}, 0, 0
  for _, m in ipairs(Positions.Members()) do
    local mine = me and ((m.guid and m.guid == me.guid) or (not m.guid and m.name == me.name))
    if not mine then
      total = total + 1
      local nearby = m.zone == myZone and myZone ~= ""
      if not settings.rosterMyZone or nearby then
        local lfg = isLooking(m)
        if lfg then seeking = seeking + 1 end
        if not (settings.rosterLFG and settings.sharePosition) or lfg then
          local place = m.zone ~= "" and m.zone or L.WHERE_UNKNOWN
          local fields = { ns.ClassColored(m.name, m.class), tostring(m.level or 0), place, activity(m) }
          lines[#lines + 1] = {
            member = m, cells = fields, priority = Positions.Alerting(m.peer) and 1 or lfg and 2 or nearby and 3 or 4,
          }
        end
      end
    end
  end
  table.sort(lines, function(a, b)
    if a.priority ~= b.priority then return a.priority < b.priority end
    if a.member.zone ~= b.member.zone then return a.member.zone < b.member.zone end
    if a.member.level ~= b.member.level then return a.member.level > b.member.level end
    return a.member.name < b.member.name
  end)
  return lines, total, seeking
end

local function row(i)
  if rows[i] then return rows[i] end
  local r = UI.MakeRow(frame.content, COLUMNS, i)
  r.classIcon = UI.Icon(r, "roster", 5, 5, 20)
  r.groupIcon = UI.Icon(r, "roster", 420, 7, 16)
  UI.Icon(r, "arrow", 629, 9, 12, { .72, .8, .79 })
  r:SetScript("OnClick", function(self)
    if self.member then ns.MapUI.OpenMenu(self.member) end
  end)
  r:SetScript("OnEnter", function(self)
    if self.member then ns.MapUI.ShowTooltip(self.member.peer or self.member, self) end
  end)
  r:SetScript("OnLeave", function() if GameTooltip then GameTooltip:Hide() end end)
  rows[i] = r
  return r
end

local function updateSearch()
  local sharing = Positions.Enabled()
  local guild = IsInGuild and IsInGuild()
  local active = Positions.lfg ~= nil
  frame.publish:SetText(active and L.LFG_REMOVE or L.LFG_SEND)
  frame.publish:SetEnabled(active or (sharing and guild) or false)
  UI.PaintButton(frame.publish, active and "normal" or "primary")
  frame.lfg:SetEnabled(not active)
  local value = Positions.lfgDraft or ""
  if frame.lfg:GetText() ~= value then frame.lfg:SetText(value) end
  local hint = Positions.lfgStatus or (value ~= "" and L.LFG_DRAFT or L.LFG_HINT)
  if not sharing then hint = L.LFG_PRIVATE elseif not guild then hint = L.LFG_NO_GUILD end
  frame.lfgHint:SetText(hint)
  local zone = GetZoneText and GetZoneText() or ""
  local status = sharing and L.ROSTER_SHARE or L.ROSTER_HIDDEN
  if #zone > 22 then zone = ns.Cut(zone, 21) .. "…" end
  frame.position:SetText(status .. (zone ~= "" and " · " .. zone or ""))
  frame.sos:SetEnabled(sharing and guild and Positions.SOSRemaining() == 0 or false)
end

local function updateAlert()
  local peer, count = Positions.LatestAlert()
  local banner = frame.alert
  local offset = peer and 54 or 0
  if peer then
    banner.peer = peer
    local extra = count > 1 and string.format(L.SOS_OTHERS, count - 1) or ""
    banner.title:SetText(L.SOS_TITLE .. " · " .. Positions.Where(peer) .. " · " .. UI.Ago(peer.alert.at) .. extra)
    banner.text:SetText(Positions.AlertText(peer))
    banner:Show()
  else
    banner.peer = nil
    banner:Hide()
  end
  if frame.offset ~= offset then
    frame.offset = offset
    frame.tools:SetPoint("TOPLEFT", 16, -7 - offset)
    frame.bar:SetPoint("TOPLEFT", 16, -42 - offset)
    frame.scroll:SetPoint("TOPLEFT", 16, -65 - offset)
    frame.empty:SetPoint("TOPLEFT", 22, -75 - offset)
  end
end

function RosterUI.Render()
  if not frame or not UI.Shown("roster") then return end
  local lines, total, seeking = RosterUI.Lines()
  for i, line in ipairs(lines) do
    local r, m = row(i), line.member
    UI.FillRow(r, line)
    r.member = m
    if UI.HasArt and isLooking(m) and not Positions.Alerting(m.peer) then
      r.groupIcon:Show()
      r.cells[4]:SetPoint("TOPLEFT", 442, -9)
      r.cells[4]:SetWidth(177)
    else
      r.groupIcon:Hide()
      r.cells[4]:SetPoint("TOPLEFT", 420, -9)
      r.cells[4]:SetWidth(200)
    end
    local color = RAID_CLASS_COLORS and RAID_CLASS_COLORS[m.class]
    local tint = color and { color.r, color.g, color.b } or { .8, .8, .8 }
    UI.SetIcon(r.classIcon, CLASS_ICON[m.class] or "roster", tint)
    r:Show()
  end
  for i = #lines + 1, #rows do rows[i]:Hide() rows[i].member = nil end
  frame.content:SetSize(UI.LIST_WIDTH, math.max(#lines, 1) * UI.ROW_HEIGHT)
  frame.count:SetText(total == #lines and string.format(L.ROSTER_COUNT, total) or string.format(L.ROSTER_FILTERED, #lines, total))
  frame.searching:SetText(string.format(L.ROSTER_FILTER, seeking))
  frame.searching:SetEnabled(Positions.Enabled())
  UI.PaintButton(frame.myZone, ns.db.settings.rosterMyZone and "active" or "quiet")
  UI.PaintButton(frame.searching, ns.db.settings.rosterLFG and Positions.Enabled() and "active" or "quiet")
  if #lines == 0 then
    frame.empty:SetText(total > 0 and L.ROSTER_NO_MATCH or not (IsInGuild and IsInGuild()) and L.ROSTER_NO_GUILD
      or loading and L.ROSTER_LOADING or L.ROSTER_NONE)
    frame.empty:Show()
  else frame.empty:Hide() end
  updateAlert()
  updateSearch()
  RosterUI.Tick()
end

function RosterUI.Tick()
  if not frame or not UI.Shown("roster") then return end
  local left = Positions.SOSRemaining()
  if frame.remaining ~= left then
    frame.remaining = left
    if left > 0 or not UI.HasArt then frame.horn:Hide() else frame.horn:Show() end
    frame.sos:SetText(left > 0 and string.format(L.SOS_AGAIN, left) or L.SOS_BUTTON)
    frame.sos:SetEnabled(left == 0 and Positions.Enabled() and IsInGuild and IsInGuild() or false)
  end
  if frame.alert.peer and not Positions.Alerting(frame.alert.peer) then RosterUI.Render() end
end

function RosterUI.Refresh()
  if not frame or not UI.Shown("roster") or pending then return end
  pending = true
  C_Timer.After(ns.Data.ROSTER_REFRESH, function()
    pending, loading = false, false
    ns.Safe("roster.render", RosterUI.Render)
  end)
end

local function filter(key)
  ns.db.settings[key] = not ns.db.settings[key]
  frame.scroll:SetVerticalScroll(0)
  RosterUI.Render()
end

local function publish()
  local input = frame.lfg:GetText() or ""
  if not Positions.lfg and not input:find("%S") then
    frame.lfgHint:SetText(L.LFG_REQUIRED)
    return
  end
  frame.lfg:ClearFocus()
  Positions.SetLFG(Positions.lfg and "" or input)
end

local function build(panel)
  frame = panel
  local banner = CreateFrame("Frame", nil, panel, "BackdropTemplate")
  frame.alert = banner
  banner:SetSize(668, 48)
  banner:SetPoint("TOPLEFT", 16, -6)
  UI.Surface(banner, { .22, .11, .10 }, { .58, .27, .19 })
  UI.Icon(banner, "swords", 12, 11, 26, { 1, .66, .51 })
  banner.title = UI.Label(banner, "", 50, 6, 480, "GameFontNormal")
  banner.text = UI.Label(banner, "", 50, 25, 480)
  banner.whisper = UI.MakeButton(banner, L.MENU_WHISPER, 110, "danger")
  banner.whisper:SetPoint("RIGHT", -12, 0)
  banner.whisper:SetScript("OnClick", function() if banner.peer then ns.MapUI.Whisper(banner.peer) end end)

  local tools = CreateFrame("Frame", nil, panel)
  frame.tools = tools
  tools:SetSize(668, 30)
  UI.Label(tools, L.ROSTER_TITLE, 0, 4, 160, "GameFontNormalLarge")
  frame.count = UI.Label(tools, "", 162, 8, 168)
  frame.myZone = UI.MakeButton(tools, L.ROSTER_LOCAL, 110)
  frame.myZone:SetPoint("TOPRIGHT", -164, 0)
  frame.myZone:SetScript("OnClick", function() filter("rosterMyZone") end)
  frame.searching = UI.MakeButton(tools, "", 156)
  frame.searching:SetPoint("TOPRIGHT")
  frame.searching:SetScript("OnClick", function() filter("rosterLFG") end)
  UI.MakeColumnHeaders(panel, COLUMNS, -42)
  UI.ScrollList(panel, 65, 115)
  frame.empty = UI.Label(panel, "", 22, 75, 608)

  UI.Label(panel, L.ROSTER_SEARCH, 16, 318, 105, "GameFontNormalSmall")
  frame.lfg = CreateFrame("EditBox", nil, panel, "InputBoxTemplate")
  frame.lfg:SetSize(426, 22)
  frame.lfg:SetPoint("TOPLEFT", 127, -312)
  frame.lfg:SetAutoFocus(false)
  frame.lfg:SetMaxLetters(60)
  if frame.lfg.SetMaxBytes then frame.lfg:SetMaxBytes(80) end
  frame.lfg:SetScript("OnEnterPressed", publish)
  frame.lfg:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
  frame.lfg:SetScript("OnTextChanged", function(self, user)
    if not user then return end
    Positions.lfgDraft, Positions.lfgStatus = self:GetText(), nil
    updateSearch()
  end)
  frame.publish = UI.MakeButton(panel, L.LFG_SEND, 112, "primary")
  frame.publish:SetPoint("TOPRIGHT", -16, -310)
  frame.publish:SetScript("OnClick", publish)
  frame.lfgHint = UI.Label(panel, "", 16, 343, 665)
  UI.Rect(panel, 3, 368, 694, 45, { .045, .08, .09 })
  frame.position = UI.MakeButton(panel, "", 295, "quiet")
  frame.position:SetPoint("BOTTOMLEFT", 16, 13)
  frame.position:SetScript("OnClick", function() UI.Open("settings") end)
  frame.sos = UI.MakeButton(panel, L.SOS_BUTTON, 185, "danger")
  frame.sos:SetPoint("BOTTOMRIGHT", -16, 13)
  frame.horn = UI.Icon(frame.sos, "horn", 9, 5, 16)
  UI.Icon(frame.myZone, "pin", 7, 5, 16)
  UI.Icon(banner.whisper, "chat", 5, 6, 14)
  UI.Icon(frame.position, "pin", 7, 5, 16, { .49, .84, .74 })
  frame.sos:SetScript("OnClick", function() Positions.SOS() end)
end

UI.AddTab({
  key = "roster", order = 1, label = L.TAB_GUILD, name = "WoWForeverGuildeRoster", build = build,
  show = function()
    local api = (C_GuildInfo and C_GuildInfo.GuildRoster) or GuildRoster
    if api then
      loading = true
      ns.Risky("GuildRoster", pcall, api)
      RosterUI.Refresh()
    end
    RosterUI.Render()
  end,
  refresh = RosterUI.Render,
})

function RosterUI.Toggle() UI.Toggle("roster") end
function RosterUI.Frame() return frame end
