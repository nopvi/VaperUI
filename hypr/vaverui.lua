-- VaverUI HUD + rail integration for Hyprland (Lua config, Hyprland 0.57+).
-- Installed/managed by vaverui's install.sh.  It is idempotent:
-- running the installer again overwrites this file with the current version.

local home = os.getenv("HOME")
local bin = home .. "/.local/bin/vaverui"
local hyprbars_plugin = home .. "/.local/lib/hyprland/hyprbars.so"

-- Autostart the VaverUI daemon at login.  The daemon exits immediately if
-- another instance is already listening on the IPC socket.
hl.on("hyprland.start", function()
    hl.exec_cmd(bin .. " --daemon")
end)

-- Preferences window: floating, centered, comfortable default size.
hl.window_rule({
    name = "vaverui-prefs",
    match = { class = "^vaverui-prefs$" },
    float = true,
    center = true,
    size = { "900", "720" },
    rounding = 14,
})

-- Windows-style windows: every app opens as a centered floating window so it
-- can be moved and resized freely with the mouse. Delete this rule to keep
-- Hyprland's tiling layout instead.
hl.window_rule({
    name = "vaverui-float-all-windows",
    match = { class = ".*" },
    float = true,
    center = true,
})

-- Mouse-draggable title bars (hyprbars plugin, optional).
-- Build it with hypr/build-hyprbars.sh; without the plugin the floating rule
-- above still works and no title bars are shown. The plugin must be loaded
-- after startup via hyprctl — loading it through the plugin.load API while
-- the config is being parsed recurses through Hyprland's config reload and
-- crashes the compositor.
hl.on("hyprland.start", function()
    if not hl.plugin.hyprbars then
        hl.exec_cmd("test -f '" .. hyprbars_plugin .. "' && hyprctl plugin load '" .. hyprbars_plugin .. "'")
    end
end)

if hl.plugin.hyprbars then
    hl.config({
        plugin = {
            hyprbars = {
                enabled = true,
                bar_height = 32,
                bar_color = "rgba(2a2320f2)",
                bar_text_font = "JetBrainsMono Nerd Font",
                bar_text_size = 12,
                bar_text_weight = "semibold",
                bar_text_align = "center",
                bar_padding = 12,
                bar_button_padding = 8,
                bar_buttons_alignment = "right",
                bar_part_of_window = true,
                icon_on_hover = false,
                inactive_button_color = "rgba(229,143,156,0.35)",
                col = { text = "rgb(fff8ec)" },
                on_double_click = [[hyprctl dispatch 'hl.dsp.window.fullscreen({ mode = "maximized", action = "toggle" })']],
            },
        },
    })

    -- Right-aligned: first added sits rightmost (close, then maximize).
    hl.plugin.hyprbars.add_button({
        bg_color = "rgb(c94f4f)",
        fg_color = "rgb(fff8ec)",
        size = 12,
        icon = "✕",
        action = "hyprctl dispatch 'hl.dsp.window.close()'",
    })

    hl.plugin.hyprbars.add_button({
        bg_color = "rgb(e58f9c)",
        fg_color = "rgb(2a2320)",
        size = 12,
        icon = "□",
        action = [[hyprctl dispatch 'hl.dsp.window.fullscreen({ mode = "maximized", action = "toggle" })']],
    })
end

-- Frosted glass for popovers when decoration:blur is enabled, and no
-- Hyprland open/close animation on the layer surfaces (the HUD animates
-- itself; only the GTK popovers are affected).
hl.layer_rule({
    name = "vaverui-panel-blur",
    match = { namespace = "^vaverui-panel$" },
    blur = true,
    ignore_alpha = 0.2,
})
hl.layer_rule({
    name = "vaverui-panel-no-anim",
    match = { namespace = "^vaverui-panel$" },
    no_anim = true,
})

-- Tap Super (the Windows key) to toggle the Start menu, like the Windows
-- Start button.  release-only means Super combos (Super + R, Super + drag,
-- etc.) do not fire it accidentally.
hl.bind("Super_L", hl.dsp.exec_cmd(bin .. " launcher"), { release = true })

-- Optional keybinds (SUPER + ALT + ...).  Delete this block if you prefer to
-- bind the commands yourself; every action is also available via IPC:
--   vaverui panel <apps|hub|volume|brightness|wifi|power|theme|widgets|docker|smarthome|moss|ai>
hl.bind("SUPER + ALT + Space", hl.dsp.exec_cmd(bin .. " panel apps"))
hl.bind("SUPER + ALT + A",     hl.dsp.exec_cmd(bin .. " toggle-ai"))
hl.bind("SUPER + ALT + F",     hl.dsp.exec_cmd(bin .. " toggle-focus"))
hl.bind("SUPER + ALT + H",     hl.dsp.exec_cmd(bin .. " toggle-widgets"))
hl.bind("SUPER + ALT + R",     hl.dsp.exec_cmd(bin .. " panel hub"))
hl.bind("SUPER + ALT + P",     hl.dsp.exec_cmd(bin .. " prefs"))
hl.bind("SUPER + ALT + M",     hl.dsp.exec_cmd(bin .. " moss pet"))
hl.bind("SUPER + ALT + comma", hl.dsp.exec_cmd(bin .. " panel volume"))
