"""Annonces en jeu. Le client Lua est simulé, les minuteries sont pilotées sans attendre."""

import pytest

from .test_addon import boot, login


def click(button):
    button.scripts.OnClick(button)


@pytest.fixture
def client():
    lua = boot()
    login(lua)
    g = lua.globals()
    yield lua, g, g._NS.UI
    assert not list(g.WoWForeverGuildeDB.errors.values())


def appearance(g, ui):
    ui.Open("settings", "alerts")
    panel = g.WoWForeverGuildeSettings
    click(panel.modes.appearance)
    assert panel.groups.appearance.shown and not panel.groups.display.shown
    return panel.groups.appearance


def test_every_sample_is_local_and_uses_the_real_renderer(client):
    _, g, ui = client
    panel = appearance(g, ui)
    history = g.WoWForeverGuildeDB.history
    before = (len(history), len(g._CHAT), len(g._SOUNDS), len(g._SOUND_FILES), ui.ToastSource())
    samples = [
        ("pvp", "Death", "banner", 6),
        ("death", "Death", "banner", 5),
        ("kill", "Feed1", "banner", 4),
        ("seen", "Death", "banner", 7),
        ("bounty", "Death", "banner", 6),
        ("big", "Death", "feat", 8),
        ("level", "Death", "banner", 5),
        ("max", "Death", "feat", 10),
        ("streak", "Streak", "feat", 5),
        ("sos", "Alert", "banner", 7),
        ("sos", "Alert", "banner", 7),
    ]
    for kind, frame, mode, duration in samples:
        click(panel.test)
        shown = g["WoWForeverGuilde" + frame]
        assert shown.shown and shown.item.kind == kind and shown.mode == mode
        assert shown.mouseEnabled is False and shown.item.stop - shown.item.start == duration
        assert shown.item.timer is None
        if kind == "kill":
            assert shown.point[4] + shown.width / 2 == g.UIParent.GetWidth() / 2
            assert shown.text.text == shown.item.text and "Mauvaise idée" in shown.text.text
        if kind == "max":
            anim = g.WoWForeverGuildeLevelMax
            assert anim.shown and anim.strata == "FULLSCREEN" and anim.tex.texture.endswith("\\Rickroll")
        if frame == "Alert" and panel.index == len(samples):
            assert g.WoWForeverGuildeStreak.mode == "strip"
            assert "Korrak" in g.WoWForeverGuildeStreak.text.text
        g._ADVANCE(duration)
        assert not shown.shown
        if kind == "max":
            assert not anim.shown
        click(panel.next)
    assert panel.index == 1
    click(panel.prev)
    assert panel.index == len(samples)
    assert (len(history), len(g._CHAT), len(g._SOUNDS), len(g._SOUND_FILES), ui.ToastSource()) == before


def test_level_max_preview_stops_on_change_and_respects_the_animation_setting(client):
    _, g, ui = client
    panel = appearance(g, ui)
    for _ in range(7):
        click(panel.next)
    panel.animate.checked = False
    click(panel.animate)
    click(panel.test)
    assert g.WoWForeverGuildeLevelMax is None
    panel.animate.checked = True
    click(panel.animate)
    anim = g.WoWForeverGuildeLevelMax
    assert anim.shown
    anim.scripts.OnUpdate(anim, 1)
    g._FIRE("DISPLAY_SIZE_CHANGED")
    assert anim.elapsed == 1
    click(panel.next)
    click(panel.test)
    assert not anim.shown
    g._COMBAT = True
    g._FIRE("PLAYER_REGEN_DISABLED")
    g.SlashCmdList.WOWFOREVERGUILDE("niveau 60")
    assert anim.shown and anim.strata == "MEDIUM"
    ui.ShowSeen("A", "Cible en vue", "Féralas", "50 po par kill", "A")
    assert not anim.shown


def test_latest_honorable_kill_uses_the_main_anchor_even_in_combat(client):
    lua, g, ui = client
    hunters = lua.table_from([lua.table(name="Lyss")])
    g._COMBAT = True
    g._FIRE("PLAYER_REGEN_DISABLED")
    ui.ShowKill("Korrak", hunters, "Victoire de Lyss", "Féralas", 1, False, False)
    banner = g.WoWForeverGuildeFeed1
    assert banner.shown and banner.mode == "banner" and banner.text.text == "Victoire de Lyss"
    assert banner.point[4] + banner.width / 2 == g.UIParent.GetWidth() / 2
    g._ADVANCE(1)
    ui.ShowKill("Autre", hunters, "Deuxième victoire", "Durotar", 2, False, False)
    older = g.WoWForeverGuildeFeed2
    assert banner.text.text == "Deuxième victoire" and banner.footer.text == "Durotar"
    assert older.mode == "small" and "Korrak" in older.text.text
    assert older.point[4] > banner.point[4] + banner.width
    g._ADVANCE(3)
    assert not older.shown and banner.shown
    g._ADVANCE(1)
    assert not banner.shown


def test_manual_appearance_and_drag_survive_reload_and_have_no_mouse_target_in_combat(client):
    _, g, ui = client
    panel = appearance(g, ui)
    config = g.WoWForeverGuildeDB.settings.notices
    for _ in range(18):
        click(panel.scale.plus)
        click(panel.opacity.minus)
        click(panel.duration.minus)
    assert (config.scale, config.opacity, config.duration) == (150, 20, 50)
    panel.animate.checked = False
    click(panel.animate)
    click(panel.test)
    banner = g.WoWForeverGuildeDeath
    assert banner.scale == 1.5 and banner.backdrop[4] == pytest.approx(0.2)
    assert banner.scripts.OnUpdate is None and banner.alpha == 1
    g._ADVANCE(3)
    assert not banner.shown
    click(panel.edit)
    editor = g.WoWForeverGuildeNoticeEditor
    assert editor.shown and editor.main.mouseEnabled and editor.side.mouseEnabled
    for handle in (editor.main, editor.side):
        handle.scripts.OnDragStop(handle)
    assert 0 < config.main.x < 1 and 0 < config.side.y < 1
    editor.Hide(editor)
    g._NS.Store.Init()
    saved = g.WoWForeverGuildeDB.settings.notices
    assert saved.main.x == config.main.x and saved.scale == 150 and saved.animate is False
    click(panel.test)
    assert banner.point[4] == pytest.approx(100)
    click(panel.edit)
    g._COMBAT = True
    g._FIRE("PLAYER_REGEN_DISABLED")
    assert not editor.shown
    click(panel.edit)
    assert not editor.shown
    g._COMBAT = False
    g._FIRE("PLAYER_REGEN_ENABLED")
    click(panel.reset)
    defaults = g.WoWForeverGuildeDB.settings.notices
    assert defaults.main is None and defaults.side is None
    assert (defaults.scale, defaults.opacity, defaults.duration) == (100, 95, 100)
    assert defaults.compact and defaults.animate


def test_sos_takes_priority_and_groups_only_the_right_kill(client):
    lua, g, ui = client
    hunters = lua.table_from([{"name": "Lyss", "class": "ROGUE"}], recursive=True)
    ui.ShowSeen("A", "Cible en vue", "Féralas", "2 × Lotus noir par kill", "A")
    ui.ShowKill("Korrak", hunters, "Victoire de Lyss", "Féralas", 1, False, False)
    ui.ShowStreak("triple", hunters, True, False, "Korrak")
    ui.ShowAlert(lua.table(map=1, zone="Féralas", sub="Camp Mojache"), "SOS")
    sos, streak = g.WoWForeverGuildeAlert, g.WoWForeverGuildeStreak
    assert sos.shown and sos.footer.text == "Féralas · Camp Mojache"
    assert not g.WoWForeverGuildeDeath.shown
    assert g.WoWForeverGuildeFeed1.reward.text == "2 × Lotus noir par kill"
    assert streak.mode == "strip" and "Korrak" in streak.names.text
    assert g.WoWForeverGuildeFeed2 is None
    ui.ShowKill("Autre", hunters, "Autre victoire", "Durotar", 2, False, False)
    assert "Autre" in g.WoWForeverGuildeFeed2.text.text and "Korrak" in streak.names.text
    assert sos.mouseEnabled is False and streak.mouseEnabled is False
    assert streak.point[5] <= sos.point[5] - sos.height
    g._ADVANCE(4)
    assert sos.shown and streak.shown and "Korrak" not in streak.names.text
    g._ADVANCE(1)
    assert sos.shown and not streak.shown
    g._ADVANCE(2)
    assert not sos.shown and not g.WoWForeverGuildeFeed1.shown


def test_combat_reflows_without_replaying_sounds_or_restarting_timers(client):
    lua, g, ui = client
    info = lua.table(name="Aelwen", level=54, zone="Féralas", **{"class": "MAGE"})
    ui.ShowDeath(info, "Une très longue phrase.", None, False)
    banner = g.WoWForeverGuildeDeath
    sounds = len(g._SOUNDS)
    g._ADVANCE(1)
    banner.scripts.OnUpdate(banner)
    assert banner.alpha == 1
    g._COMBAT = True
    g._FIRE("PLAYER_REGEN_DISABLED")
    assert not banner.shown and g.WoWForeverGuildeFeed1.item.kind == "death"
    assert g.WoWForeverGuildeDB.history[1].text == "Une très longue phrase."
    g._ADVANCE(2)
    g._COMBAT = False
    g._FIRE("PLAYER_REGEN_ENABLED")
    assert banner.shown and not g.WoWForeverGuildeFeed1.shown
    g._ADVANCE(1.8)
    banner.scripts.OnUpdate(banner)
    assert 0 < banner.alpha < 1
    g._ADVANCE(0.2)
    assert not banner.shown and len(g._SOUNDS) == sounds
    assert not g._BLOCKED


def test_real_alert_interrupts_sample_and_guards_the_priority_slot(client):
    lua, g, ui = client
    panel = appearance(g, ui)
    click(panel.test)
    ui.ShowSeen("A", "Cible en vue", "Féralas", "50 po par kill", "A")
    banner = g.WoWForeverGuildeDeath
    assert banner.item.kind == "seen"
    click(panel.test)
    assert banner.item.kind == "seen"
    ui.ShowLevel(lua.table(name="Aelwen", guid="A", level=42), "Ding !", False, False, False)
    assert banner.item.kind == "seen" and g.WoWForeverGuildeFeed1.item.kind == "level"
    g._ADVANCE(6)
    assert banner.shown and not g.WoWForeverGuildeFeed1.shown
    g._ADVANCE(1)
    assert not banner.shown


def test_same_frame_pool_when_a_burst_exceeds_the_limit(client):
    lua, g, ui = client
    hunters = lua.table_from([lua.table(name="Lyss")])
    for index in range(3):
        ui.ShowKill(f"Ennemi{index}", hunters, "Une victoire", "Féralas", index, False, False)
    count = len(g._FRAMES)
    for index in range(3, 55):
        ui.ShowKill(f"Ennemi{index}", hunters, "Une victoire", "Féralas", index, False, False)
    assert len(g._FRAMES) == count and len(g.WoWForeverGuildeDB.history) == 55
    assert ui.ToastPending("kill:54") and not ui.ToastPending("kill:0")
    assert "Ennemi52" in g.WoWForeverGuildeFeed3.text.text
    g._ADVANCE(4)
    assert not ui.ToastPending("kill:54")
    assert not g.WoWForeverGuildeFeed1.shown


def test_small_screen_stacks_overlapping_groups_and_restores_positions(client):
    lua, g, ui = client
    g._SCREEN_W, g._SCREEN_H = 820, 550
    cfg = g.WoWForeverGuildeDB.settings.notices
    cfg.scale = 150
    cfg.main = lua.table(x=0.5, y=0.4)
    cfg.side = lua.table(x=0.5, y=0.4)
    hunters = lua.table_from([lua.table(name="Lyss")])
    ui.ShowAlert(lua.table(map=1, zone="Féralas"), "SOS")
    ui.ShowStreak("triple", hunters, True, False, "Autre")
    for i in range(3):
        ui.ShowKill(f"Cible{i}", hunters, "Une victoire", "Féralas", i, False, False)
    groups = [g.WoWForeverGuildeAlert, g.WoWForeverGuildeStreak]
    groups += [g[f"WoWForeverGuildeFeed{i}"] for i in range(1, 4)]
    for width, height in [(820, 550), (1280, 720), (1920, 1080)]:
        g._SCREEN_W, g._SCREEN_H = width, height
        g._FIRE("DISPLAY_SIZE_CHANGED")
        boxes = []
        for frame in groups:
            assert frame.shown and frame.mouseEnabled is False
            left = frame.point[4] * frame.scale
            top = -frame.point[5] * frame.scale
            right, bottom = left + frame.width * frame.scale, top + frame.height * frame.scale
            assert 0 <= left < right <= width
            assert 0 <= top < bottom <= height
            for x1, y1, x2, y2 in boxes:
                assert right <= x1 or x2 <= left or bottom <= y1 or y2 <= top
            boxes.append((left, top, right, bottom))


def test_slash_command_animation_switch_and_compact_opt_out(client):
    lua, g, ui = client
    g.SlashCmdList.WOWFOREVERGUILDE("annonces")
    panel = g.WoWForeverGuildeSettings.groups.appearance
    assert panel.shown and panel.index == 1
    for control in (panel.animate, panel.compact):
        control.checked = False
        click(control)
    g._COMBAT = True
    g._FIRE("PLAYER_REGEN_DISABLED")
    ui.ShowLevel(lua.table(name="Aelwen", guid="A", level=60), "GG", False, False, False)
    assert g.WoWForeverGuildeDeath.mode == "feat" and g.WoWForeverGuildeDeath.shown
    assert g.WoWForeverGuildeLevelMax is None and g.WoWForeverGuildeDeath.alpha == 1
    ui.ShowSeen("B", "Une cible", "Un lieu", "100 po par kill", "B")
    assert g.WoWForeverGuildeDeath.item.kind == "seen"
    assert g.WoWForeverGuildeFeed1.item.kind == "max"
    assert not g._BLOCKED
