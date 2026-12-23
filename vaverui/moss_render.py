"""Moss companion renderer and state machine (Cairo port of extension/moss.js).

Draws the pixel-art creature in logical coordinates (2x pixel cells) scaled
onto any Cairo surface.  It supports the five species (moss, pebble, bramble,
lumi, pip), the five skins, autonomous roaming, sleeping, petting, dragging,
dancing, thinking, weather props, focus book, confetti and thought bubbles.
"""

import math
import random
import time

from .themes import resolve_moss_config

DAY = 86400.0


def _ease(cur, target, rate):
    if abs(cur - target) < 0.005:
        return target
    return cur + (target - cur) * rate


class MossState:
    def __init__(self, area=None, cfg=None, seed=None):
        now = time.monotonic()
        self.rng = random.Random(seed)
        self.area = area or (60, 240, 1500, 640)
        self.start_now(now)

    def start_now(self, now):
        x, y, w, h = self.area
        self.x = x + w * 0.62
        self.y = y + h * 0.72
        self.facing = 1
        self.mood = "calm"
        self.mood_until = 0.0
        self.hop_y = 0.0
        self.hop_until = 0.0
        self.bob_y = 0.0
        self.sway_x = 0.0
        self.lean_x = 0.0
        self.sprout_tilt = 0.0
        self.arm_l_y = 0.0
        self.arm_r_y = 0.0
        self.arm_l_x = 0.0
        self.arm_r_x = 0.0
        self.foot_lift_l = 0.0
        self.foot_lift_r = 0.0
        self.foot_dx_l = 0.0
        self.foot_dx_r = 0.0
        self.body_h = 10.0
        self.body_y = 0.0
        self.eye_state = "open"
        self.eye_target = [0.0, 0.0]
        self.eye_shift = [0.0, 0.0]
        self.blink_until = 0.0
        self.last = now
        self.roam_target = None
        self.roam_until = 0.0
        self.next_roam = now + 3.5
        self.dragging = False
        self.sleeping = False
        self.force_sleep = False
        self.hovered = False
        self.pressed = False
        self.pointer = None
        self.thought_text = ""
        self.thought_until = 0.0
        self.yawned_for_sleep = False
        self.confetti_until = 0.0
        self.land_until = 0.0
        self.cheer_until = 0.0
        self.prev_x = self.x
        self.prev_y = self.y
        self.dirty_rect = None

    # ------------------------------------------------------------- interactions
    def feel(self, mood, now=None):
        now = time.monotonic() if now is None else now
        self.last = now
        self.yawned_for_sleep = False
        aliases = {
            "happy": "cheer", "concerned": "worried", "sad": "cry",
            "surprise": "cheer", "curious": "approach", "fail": "worried",
            "wake": "wake", "approach": "approach",
        }
        mood = aliases.get(mood, mood)
        self.mood = mood
        if mood in ("pet", "love"):
            self.mood_until = now + 2.0
            if mood == "pet":
                self.hop_until = now + 0.5
        elif mood in ("approach",):
            self.mood_until = now + 2.4
        elif mood in ("roam", "run"):
            self.mood_until = 0.0
            self.sleeping = False
            if not getattr(self, "roam_target", None):
                self.roam_target = self._pick_roam()
            self.roam_until = now + 7.5
        elif mood == "cheer":
            self.mood_until = now + 1.2
            self.cheer_until = now + 1.2
            self.hop_until = now + 0.5
        elif mood == "dance":
            self.mood_until = now + 6.0
        elif mood == "thinking":
            self.mood_until = now + 12.0
        elif mood == "wake":
            self.mood_until = now + 0.9
            self.sleeping = False
            self.force_sleep = False
        elif mood == "yawn":
            self.mood_until = now + 1.6
        elif mood == "berry":
            self.mood_until = now + 2.4
        elif mood == "worried":
            self.mood_until = now + 3.0
        elif mood == "cry":
            self.mood_until = now + 4.5
        elif mood == "shy":
            self.mood_until = now + 2.8
        elif mood == "land":
            self.mood_until = now + 0.8
            self.land_until = now + 0.7
        elif mood == "sleep":
            self.sleeping = True
        elif mood == "calm":
            self.sleeping = False
        if mood == "calm":
            self.mood_until = 0.0

    def think(self, text, now=None, duration=4.5):
        now = time.monotonic() if now is None else now
        self.thought_text = str(text or "")[:60]
        self.thought_until = now + duration

    def confetti(self, now=None):
        now = time.monotonic() if now is None else now
        self.confetti_until = now + 1.6

    def contains(self, px, py, scale=1.0):
        """Hit test in screen coordinates using the logical sprite bounds."""
        left = self.x - 6 * scale
        right = self.x + 48 * scale
        top = self.y - 12 * scale
        bottom = self.y + 48 * scale
        return left <= px <= right and top <= py <= bottom

    def grab(self, px, py, scale=1.0, now=None):
        now = time.monotonic() if now is None else now
        self.dragging = True
        self.pressed = True
        self.drag_dx = self.x - px
        self.drag_dy = self.y - py
        self.roam_target = None
        self.sleeping = False
        self.feel("carry", now)

    def drag_to(self, px, py, scale=1.0):
        if not self.dragging:
            return
        x, y, w, h = self.area
        self.x = max(x - 20 * scale, min(x + w - 20 * scale, px + self.drag_dx))
        self.y = max(y - 20 * scale, min(y + h - 30 * scale, py + self.drag_dy))

    def release(self, now=None):
        dragged = self.pressed
        self.dragging = False
        self.pressed = False
        if dragged:
            self.feel("land", now)
        return dragged

    def pet(self, now=None):
        now = time.monotonic() if now is None else now
        self.feel("pet", now)
        self.think(self.rng.choice(["hehe, that tickles!", "purrr...", "more pets please!"]), now, 2.2)

    # -------------------------------------------------------------------- update
    def _pick_roam(self):
        x, y, w, h = self.area
        return (
            x + self.rng.uniform(0.04, 0.96) * w,
            y + self.rng.uniform(0.35, 0.96) * h,
        )

    def _apply_mood(self, mood, now):
        self.mood = mood
        if mood == "calm":
            self.body_h, self.body_y, self.eye_state = 10.0, 0.0, "open"
            self.eye_target = [0.0, 0.0]
        elif mood in ("approach", "roam", "run"):
            self.body_h, self.body_y, self.eye_state = 10.0, 0.0, "open"
        elif mood == "dance":
            self.body_h, self.body_y, self.eye_state = 10.0, 0.0, "happy"
        elif mood in ("love", "pet"):
            self.body_h, self.body_y, self.eye_state = 8.6, 1.4, "happy"
        elif mood == "carry":
            self.body_h, self.body_y, self.eye_state = 10.4, -0.5, "open"
        elif mood == "worried":
            self.body_h, self.body_y, self.eye_state = 10.0, 0.0, "open"
        elif mood == "cry":
            self.body_h, self.body_y, self.eye_state = 9.2, 0.8, "open"
        elif mood == "shy":
            self.body_h, self.body_y, self.eye_state = 9.6, 0.4, "open"
        elif mood == "yawn":
            self.body_h, self.body_y, self.eye_state = 11.2, -1.2, "happy"
        elif mood == "land":
            self.body_h, self.body_y, self.eye_state = 8.4, 1.6, "open"
        elif mood in ("thinking", "cheer", "fail", "berry", "wake"):
            self.body_h, self.body_y = 10.0, 0.0
            self.eye_state = "happy" if mood in ("cheer", "berry") else "open"
        elif mood == "sleep":
            self.body_h, self.body_y, self.eye_state = 10.0, 0.0, "lines"
            self.sleeping = True

    def update(self, dt, now, cfg=None, playing=False, focus_running=False, pointer=None,
               reduced=False, allow_roam=True, docked=None):
        dt = max(0.0, min(dt, 0.1))
        mc = resolve_moss_config(cfg) if cfg is not None else None
        self.prev_x, self.prev_y = self.x, self.y

        px, py = pointer if pointer else (self.x + 20, self.y + 20)
        cx, cy = self.x + 24, self.y + 18
        ptr_dx, ptr_dy = px - cx, py - cy
        ptr_dist = math.hypot(ptr_dx, ptr_dy)
        self.hovered = ptr_dist < 46

        if self.dragging:
            active = "carry"
        elif now < self.mood_until and self.mood not in ("dance", "thinking"):
            active = self.mood
        elif self.mood == "thinking" and now < self.mood_until:
            active = "thinking"
        elif playing and not reduced and not self.sleeping:
            active = "dance"
        elif self.mood == "dance" and now < self.mood_until:
            active = "dance"
        elif self.mood in ("roam", "run") and self.roam_target:
            active = self.mood
        else:
            age = now - self.last
            sleep_at = mc["sleep_timeout_sec"] if mc else 25.0
            yawn_at = max(5.0, sleep_at - 4.0)
            if self.mood == "yawn" and now >= self.mood_until:
                active = "sleep"
            elif age > yawn_at and age <= sleep_at and not self.yawned_for_sleep and not reduced and self.mood == "calm":
                self.yawned_for_sleep = True
                active = "yawn"
            elif age > sleep_at and self.mood not in ("roam", "run", "sleep", "carry"):
                active = "sleep"
            elif self.mood == "sleep":
                active = "sleep"
            else:
                active = "calm"

        if active not in ("sleep", "yawn") and (now - self.last) < 10:
            self.yawned_for_sleep = False

        roam_enabled = (mc["roam_enabled"] if mc else True) and allow_roam
        if (roam_enabled and active == "calm" and not reduced and not self.pressed
                and not self.dragging and now >= self.next_roam and ptr_dist >= 70):
            tx, ty = self._pick_roam()
            dist = math.hypot(tx - self.x, ty - self.y)
            active = "run" if dist > 180 else "roam"
            self.roam_target = (tx, ty)
            self.roam_until = now + 7.5

        if active != self.mood:
            self._apply_mood(active, now)
        if active in ("roam", "run") and now >= self.roam_until and not self.dragging:
            # timer expiry
            self.roam_target = None
            self.next_roam = now + self.rng.uniform(4.5, 10.0)
            active = "calm"
            self._apply_mood("calm", now)

        fast = 0.22
        target_h, target_by = 10.0, 0.0
        if active in ("love", "pet"):
            target_h = 8.6 + math.sin(now * 10.0) * 0.35
            target_by = 1.4 - math.sin(now * 10.0) * 0.25
        elif active == "land" and now < self.land_until:
            target_h, target_by = 8.4, 1.6
        elif active == "yawn":
            target_h, target_by = 11.2, -1.2
        elif active == "dance":
            beat = abs(math.sin(now * 6.5))
            target_h, target_by = (8.8, 1.2) if beat > 0.65 else (10.2, -0.2)
        elif active == "run":
            target_h, target_by = 9.4, 0.6
        elif active == "carry":
            target_h, target_by = 10.4, -0.5
        self.body_h = _ease(self.body_h, target_h, fast)
        self.body_y = _ease(self.body_y, target_by, fast)

        if now < self.hop_until:
            w = 1.0 - (self.hop_until - now) / 0.5
            self.hop_y = -15.0 * math.sin(max(0.0, w) * math.pi)
        else:
            self.hop_y = _ease(self.hop_y, 0.0, fast)

        near = ptr_dist < 240
        target_bob = target_sway = target_lean = target_sprout = 0.0
        t_arm_ly = t_arm_ry = t_arm_lx = t_arm_rx = 0.0
        t_foot_l = t_foot_r = t_foot_dxl = t_foot_dxr = 0.0

        if active in ("roam", "run"):
            if not self.roam_target:
                self.roam_target = self._pick_roam()
            tx, ty = self.roam_target
            dx, dy = tx - self.x, ty - self.y
            dist = math.hypot(dx, dy)
            if dist > 3 and now < self.roam_until:
                is_run = active == "run"
                speed = (96.0 if is_run else 52.0) * dt
                step = min(dist, speed)
                ax, ay, aw, ah = self.area
                self.x = max(ax - 20, min(ax + aw - 20, self.x + (dx / dist) * step))
                self.y = max(ay - 20, min(ay + ah - 30, self.y + (dy / dist) * step))
                if abs(dx) > 1:
                    self.facing = 1 if dx >= 0 else -1
                s = math.sin(now * (14.5 if is_run else 9.0))
                t_foot_l = (2.8 if is_run else 2.2) * max(0.0, s)
                t_foot_r = (2.8 if is_run else 2.2) * max(0.0, -s)
                t_foot_dxl = (2.4 if is_run else 1.6) * s
                t_foot_dxr = -(2.4 if is_run else 1.6) * s
                t_arm_ly = -(2.6 if is_run else 1.8) * s
                t_arm_ry = (2.6 if is_run else 1.8) * s
                t_arm_lx = (1.4 if is_run else 0.8) * s
                t_arm_rx = -(1.4 if is_run else 0.8) * s
                target_bob = -abs(s) * (5.0 if is_run else 3.0)
                target_lean = self.facing * (1.3 if is_run else 0.6)
                target_sprout = -self.facing * (1.6 if is_run else 0.8) + s * (0.8 if is_run else 0.5)
                self.last = now
            elif dist <= 3:
                self.roam_target = None
                self.next_roam = now + self.rng.uniform(4.5, 10.0)
                active = "calm"
                self._apply_mood("calm", now)
        elif active == "dance":
            p = now * 6.5
            s, c = math.sin(p), math.cos(p)
            target_bob = -abs(s) * 5.5
            target_sway = math.sin(now * 3.25) * 4.0
            t_arm_ly = -2.6 + s * 2.8
            t_arm_ry = -2.6 - s * 2.8
            t_arm_lx = c * 1.0
            t_arm_rx = -c * 1.0
            t_foot_l = 2.3 * max(0.0, s)
            t_foot_r = 2.3 * max(0.0, -s)
            t_foot_dxl = 1.2 * s
            t_foot_dxr = -1.2 * s
            target_sprout = s * 1.4
            self.eye_state = "happy"
        elif active == "wake":
            w = math.sin(now * 14.0)
            t_arm_ry = -3.2 + w * 0.8
            t_arm_rx = w * 1.2
            t_arm_ly = 0.2
            target_bob = -1.5
            target_sprout = w * 0.9
        elif active == "yawn":
            t_arm_ly = t_arm_ry = -2.8
            t_arm_lx, t_arm_rx = -0.6, 0.6
            target_bob = -0.8
            target_sprout = -0.4
            self.eye_state = "happy"
        elif active == "cheer":
            t_arm_ly = t_arm_ry = -3.2
            target_sprout = math.sin(now * 12.0) * 1.0
            self.eye_state = "happy"
        elif active in ("love", "pet"):
            w = math.sin(now * 14.0)
            target_sway = math.sin(now * 4.5) * 1.8
            t_arm_ly = -1.8 + w * 1.1
            t_arm_ry = -1.8 - w * 1.1
            t_foot_l = 1.1 * max(0.0, w)
            t_foot_r = 1.1 * max(0.0, -w)
            target_sprout = math.sin(now * 9.0) * 1.2
            self.eye_state = "happy"
        elif active == "shy":
            target_sway = math.sin(now * 6.0) * 0.7
            t_arm_ly = t_arm_ry = 0.6
            t_arm_lx, t_arm_rx = 1.6, -1.6
            t_foot_dxl, t_foot_dxr = 0.7, -0.7
            target_sprout = 0.6
        elif active == "berry":
            chew = math.sin(now * 10.0)
            t_arm_ly = t_arm_ry = 0.4 + chew * 0.3
            t_arm_lx, t_arm_rx = 2.2, -2.2
            target_bob = abs(chew) * 1.2
            target_sprout = chew * 0.5
            self.eye_state = "happy"
        elif active == "carry":
            phase = now * 16.0
            target_sway = math.sin(now * 34.0) * 1.5
            target_bob = math.sin(now * 22.0) * 0.9
            t_foot_l = 3.0 * max(0.0, math.sin(phase))
            t_foot_r = 3.0 * max(0.0, math.sin(phase + math.pi))
            t_foot_dxl = 1.4 * math.sin(phase)
            t_foot_dxr = -1.4 * math.sin(phase)
            t_arm_ly = -3.0 + math.sin(phase * 1.1) * 1.6
            t_arm_ry = -3.0 - math.sin(phase * 1.1) * 1.6
            t_arm_lx, t_arm_rx = -0.8, 0.8
            target_sprout = math.sin(now * 28.0) * 1.6
        elif active == "worried":
            target_sway = math.sin(now * 18.0) * 0.65
            t_arm_ly = t_arm_ry = -0.8
            t_arm_lx, t_arm_rx = 1.4, -1.4
            target_sprout = math.sin(now * 10.0) * 0.8
        elif active == "cry":
            target_bob = abs(math.sin(now * 7.5)) * 1.1
            target_sway = math.sin(now * 18.0) * 0.4
            t_arm_ly = -1.7 + math.sin(now * 8.0) * 0.3
            t_arm_ry = -1.7 + math.cos(now * 8.0) * 0.3
            t_arm_lx, t_arm_rx = 1.9, -1.9
            target_sprout = -1.3
        elif active == "thinking":
            target_lean = -0.75
            t_foot_r = 1.6 * max(0.0, math.sin(now * 4.2))
            t_arm_ly, t_arm_lx = 0.8, 0.6
            t_arm_ry = -2.2 + math.sin(now * 2.5) * 0.2
            t_arm_rx = -2.6
            target_bob = math.sin(now * 1.8) * 0.6
            target_sprout = math.sin(now * 2.2) * 0.55
        elif active == "sleep":
            target_bob = math.sin(now * 1.4) * 1.2
            t_arm_ly = t_arm_ry = 0.8
            target_sprout = math.sin(now * 1.4) * 0.3
            self.eye_state = "lines"
        elif active == "calm":
            target_bob = math.sin(now * 2.0) * 1.0
            target_sprout = math.sin(now * 1.8) * 0.4

        self.bob_y = _ease(self.bob_y, target_bob, fast)
        self.sway_x = _ease(self.sway_x, target_sway, 0.7 if active == "carry" else fast)
        self.lean_x = _ease(self.lean_x, target_lean, fast)
        self.sprout_tilt = _ease(self.sprout_tilt, target_sprout, 0.28)
        self.arm_l_y = _ease(self.arm_l_y, t_arm_ly, 0.34)
        self.arm_r_y = _ease(self.arm_r_y, t_arm_ry, 0.34)
        self.arm_l_x = _ease(self.arm_l_x, t_arm_lx, 0.34)
        self.arm_r_x = _ease(self.arm_r_x, t_arm_rx, 0.34)
        self.foot_lift_l = _ease(self.foot_lift_l, t_foot_l, 0.4)
        self.foot_lift_r = _ease(self.foot_lift_r, t_foot_r, 0.4)
        self.foot_dx_l = _ease(self.foot_dx_l, t_foot_dxl, 0.4)
        self.foot_dx_r = _ease(self.foot_dx_r, t_foot_dxr, 0.4)

        # Eye gaze
        if active == "approach" or self.hovered:
            self.eye_target = [max(-1.2, min(1.2, ptr_dx / 36.0)), max(-1.0, min(1.0, ptr_dy / 36.0))]
        elif active == "thinking":
            self.eye_target = [math.sin(now * 1.2) * 0.9, -0.8]
        elif active in ("carry", "worried"):
            self.eye_target = [math.sin(now * 24.0) * 0.45, 0.35]
        elif active == "shy":
            self.eye_target = [0.8, 0.3]
        elif active in ("roam", "run"):
            self.eye_target = [self.facing * 1.0, 0.0]
        elif active == "dance":
            self.eye_target = [math.sin(now * 3.0) * 0.6, 0.0]
        else:
            self.eye_target = [0.0, 0.0]
        self.eye_shift = [
            _ease(self.eye_shift[0], self.eye_target[0], fast),
            _ease(self.eye_shift[1], self.eye_target[1], fast),
        ]

        # Blink
        if not reduced and active not in ("sleep", "love", "pet", "dance", "cheer", "berry", "yawn", "carry"):
            if self.blink_until <= now and int(now * 3) % 140 == 0:
                self.blink_until = now + 0.16
        elif active not in ("love", "pet"):
            self.blink_until = 0.0
        if 0 < self.blink_until and now <= self.blink_until and active not in ("love", "pet"):
            self.eye_state = "closed"
        elif self.blink_until > 0 and now > self.blink_until:
            self.blink_until = 0.0
            if active not in ("sleep", "love", "pet", "dance", "cheer", "berry", "yawn"):
                self.eye_state = "open"

        if active == "wake" and now >= self.mood_until:
            self._apply_mood("calm", now)
        if reduced:
            self.hop_y = self.bob_y = self.sway_x = self.lean_x = self.sprout_tilt = 0.0
            self.foot_lift_l = self.foot_lift_r = self.foot_dx_l = self.foot_dx_r = 0.0
            self.arm_l_y = self.arm_r_y = self.arm_l_x = self.arm_r_x = 0.0
            self.body_h, self.body_y = 10.0, 0.0
        self.mood_now = active

    # ------------------------------------------------------------------- drawing
    @staticmethod
    def _ink(cr, hex_color, alpha=1.0):
        h = hex_color.lstrip("#")
        cr.set_source_rgba(int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0, alpha)

    def _cell(self, cr, ox, oy, gx, gy, gw, gh, color, alpha=1.0):
        cr.rectangle(ox + gx * 2, oy + gy * 2, gw * 2, gh * 2)
        self._ink(cr, color, alpha)
        cr.fill()

    def _line(self, cr, ox, oy, x1, y1, x2, y2, color, width, alpha=1.0):
        self._ink(cr, color, alpha)
        cr.set_line_width(width * 2)
        cr.move_to(ox + x1 * 2, oy + y1 * 2)
        cr.line_to(ox + x2 * 2, oy + y2 * 2)
        cr.stroke()

    def _foot(self, cr, ox, oy, gx, lift, color, shadow):
        fy = 18.0 - lift
        self._cell(cr, ox, oy, gx, fy, 1.8, 2.8, color)
        self._cell(cr, ox, oy, gx - 0.2, fy + 2.0, 2.2, 0.9, shadow)

    def draw(self, cr, base_x, base_y, scale, now, mc=None, env=None):
        """Draw Moss.  ``base_x/base_y`` are screen pixels of the logical origin."""
        mc = mc or resolve_moss_config({})
        env = env or {}
        sk = mc["skin"]
        species = mc["species"]
        is_mochi = species == "mochi"
        bulb_col = sk.get("bulb") or "#42a85a"
        bulb_dark = sk.get("bulb_dark") or sk.get("shadow", "#236b3b")
        bulb_hi = sk.get("bulb_hi") or sk.get("leaf", "#9be37a")
        spot_col = sk.get("spot") or sk.get("shadow", "#2f8f58")
        cr.save()
        cr.translate(base_x, base_y)
        cr.scale(scale, scale)

        ox = round(self.sway_x)
        oy = round(self.hop_y + self.bob_y)

        # Ground contact shadow
        if self.mood != "carry":
            lift_px = max(0.0, -(self.hop_y + self.bob_y))
            sh_scale = max(0.45, 1.0 - lift_px / 28.0)
            sh_w = 16.0 * sh_scale
            sh_x = (16.0 - sh_w / 2.0) * 2 + self.sway_x
            sh_y = 21.5 * 2
            cr.save()
            cr.translate(sh_x + sh_w, sh_y)
            cr.scale(sh_w, 2.2)
            cr.arc(0, 0, 1.0, 0, math.pi * 2)
            cr.set_source_rgba(0.05, 0.08, 0.06, 0.28 * sh_scale)
            cr.fill()
            cr.restore()

        by = self.body_y
        bh = self.body_h
        lx = self.lean_x
        bx0 = 8.0 + lx
        by0 = 8.0 + by
        ex = bx0 + 8.0 + self.eye_shift[0]
        ey = by0 + 3.2 + self.eye_shift[1]
        sx = bx0 + 7.5 + self.sprout_tilt * 0.4
        sy = by0

        # Mochi: a soft paper bun sits on the back behind the body.
        if is_mochi:
            self._cell(cr, ox, oy, bx0 + 7.0, by0 - 3.4, 10.4, 7.8, bulb_dark)
            self._cell(cr, ox, oy, bx0 + 6.4, by0 - 4.2, 10.8, 6.8, bulb_col)
            self._cell(cr, ox, oy, bx0 + 7.2, by0 - 5.6, 9.2, 2.2, bulb_col)
            self._cell(cr, ox, oy, bx0 + 8.4, by0 - 6.4, 6.8, 1.6, bulb_col)
            self._cell(cr, ox, oy, bx0 + 9.4, by0 - 6.6, 3.8, 1.2, bulb_hi)
            self._cell(cr, ox, oy, bx0 + 11.8, by0 - 6.0, 0.9, 7.4, bulb_dark, 0.75)
            self._cell(cr, ox, oy, bx0 + 7.0, by0 - 2.2, 8.8, 0.7, bulb_dark, 0.55)
            self._cell(cr, ox, oy, bx0 + 14.0, by0 - 4.4, 2.0, 1.2, bulb_hi, 0.45)
            self._cell(cr, ox, oy, bx0 + 6.8, by0 - 1.1, 3.4, 0.9, bulb_hi, 0.5)
            # Pointy stepped paper ears.
            for ear_x in (1.0, 12.6):
                self._cell(cr, ox, oy, bx0 + ear_x + 0.4, by0 - 1.5, 2.0, 2.1, sk["body"])
                self._cell(cr, ox, oy, bx0 + ear_x + 0.8, by0 - 2.7, 1.3, 1.4, sk["body"])
                self._cell(cr, ox, oy, bx0 + ear_x + 0.95, by0 - 1.8, 0.8, 1.1, sk["shadow"], 0.85)

        # Back legs
        self._foot(cr, ox, oy, 11.5 - self.foot_dx_l * 0.6, self.foot_lift_l, sk["shadow"], sk["shadow"])
        self._foot(cr, ox, oy, 18.5 + self.foot_dx_r * 0.6, self.foot_lift_r, sk["shadow"], sk["shadow"])

        # Body
        self._cell(cr, ox, oy, bx0 + 1, by0, 14, bh, sk["body"])
        self._cell(cr, ox, oy, bx0, by0 + 1, 16, max(1.0, bh - 2.0), sk["body"])
        self._cell(cr, ox, oy, bx0 + 2, by0, 10, 1.2, sk["highlight"])
        self._cell(cr, ox, oy, bx0 + 1, by0 + 1, 3, 2, sk["highlight"])
        self._cell(cr, ox, oy, bx0 + 3, by0 + 2.5, 10, max(1.0, bh - 4.5), sk["belly"])
        self._cell(cr, ox, oy, bx0 + 1, by0 + bh - 1.3, 14, 1.3, sk["shadow"])

        # Front feet
        self._foot(cr, ox, oy, 9.2 + self.foot_dx_l, self.foot_lift_l, sk["body"], sk["shadow"])
        self._foot(cr, ox, oy, 20.8 + self.foot_dx_r, self.foot_lift_r, sk["body"], sk["shadow"])

        # Species effects + accessories
        reduced = bool(env.get("reduced"))
        hovered = bool(env.get("hovered"))
        wiggle = math.sin(now * 9.0) * 0.7 if (hovered and not self.sleeping and not reduced) else 0.0
        st = self.sprout_tilt + wiggle
        hr_now = time.localtime().tm_hour
        hr = time.localtime().tm_hour
        if species == "mochi":
            # Soft paper-patch freckles on forehead and flank.
            self._cell(cr, ox, oy, bx0 + 2.8, by0 + 0.4, 1.8, 1.2, spot_col)
            self._cell(cr, ox, oy, bx0 + 11.6, by0 + 0.3, 1.7, 1.1, spot_col)
            self._cell(cr, ox, oy, bx0 + 1.6, by0 + 5.8, 1.4, 1.4, spot_col)
            self._cell(cr, ox, oy, bx0 + 13.1, by0 + 6.4, 1.3, 1.2, spot_col)
        elif species == "lumi":
            self._cell(cr, ox, oy, bx0 + 5.2, by0 + 4.0, 5.6, 3.2, sk["leaf_hi"], 0.55)
        elif species == "pip":
            wag = 0.0 if reduced else math.sin(now * 6.5) * 1.4
            tx = bx0 - 3.6 if self.facing > 0 else bx0 + 16.4
            self._cell(cr, ox, oy, tx, by0 + 5.2 + wag * 0.4, 3.4, 2.2, sk["body"])
            self._cell(cr, ox, oy, tx + (-0.4 if self.facing > 0 else 1.2), by0 + 5.0 + wag * 0.5, 1.4, 1.4, sk["highlight"])

        if (self.sleeping or self.mood == "sleep") and (hr_now >= 21 or hr_now < 6):
            self._cell(cr, ox, oy, bx0 + 2.0, by0 - 1.4, 12.0, 2.0, "#cfe3d6")
            self._cell(cr, ox, oy, bx0 + 3.5, by0 - 3.6, 8.5, 2.4, "#4c6d94")
            self._cell(cr, ox, oy, bx0 + 5.5 + st, by0 - 5.2, 4.2, 2.0, "#4c6d94")
            self._cell(cr, ox, oy, bx0 + 9.2 + st * 1.4, by0 - 4.4, 1.8, 1.8, "#fff7f2")
        elif species == "pebble":
            self._cell(cr, ox, oy, bx0 + 2.2, sy - 2.0, 3.4, 2.4, sk["highlight"])
            self._cell(cr, ox, oy, bx0 + 10.4, sy - 2.0, 3.4, 2.4, sk["highlight"])
            self._cell(cr, ox, oy, sx - 2.6 + st * 0.4, sy - 3.4, 6.4, 1.5, sk["leaf"])
        elif species == "bramble":
            for kx in (2.2, 6.8, 11.4):
                self._cell(cr, ox, oy, bx0 + kx + st * 0.25, sy - 2.4, 2.4, 2.4, sk["shadow"])
                self._cell(cr, ox, oy, bx0 + kx + 0.5 + st * 0.35, sy - 3.6, 1.4, 1.4, sk["leaf"])
        elif species == "lumi":
            float_y = 0.0 if reduced else math.sin(now * 3.5) * 0.9
            self._cell(cr, ox, oy, sx - 3.0 + st * 0.3, sy - 4.2 + float_y, 7.0, 1.3, sk["leaf_hi"], 0.9)
            self._cell(cr, ox, oy, sx - 1.5 + st * 0.3, sy - 5.5 + float_y, 4.0, 1.0, "#ffffff", 0.75)
        elif species == "pip":
            for ex_off in (1.8, 11.2):
                self._cell(cr, ox, oy, bx0 + ex_off, sy - 3.2, 3.0, 3.2, sk["body"])
                self._cell(cr, ox, oy, bx0 + ex_off + 0.6, sy - 4.4, 1.8, 1.6, sk["highlight"])
                self._cell(cr, ox, oy, bx0 + ex_off + 0.8, sy - 2.4, 1.4, 1.8, "#f4b0c3")
        elif species == "moss":
            self._cell(cr, ox, oy, sx, sy - 2.2, 1.1, 2.4, sk["stem"])
            self._cell(cr, ox, oy, sx - 2.2 + st, sy - 3.6, 2.5, 1.6, sk["leaf"])
            self._cell(cr, ox, oy, sx + 0.8 + st, sy - 3.8, 2.6, 1.6, sk["leaf"])
            self._cell(cr, ox, oy, sx + 1.2 + st, sy - 3.8, 1.4, 0.8, sk["leaf_hi"])
            bond = env.get("bond", 0)
            if bond >= 8:
                fx, fy = sx + 0.1 + st, sy - 5.4
                for dx, dy in ((-1.1, 0), (0.9, 0), (-0.1, -0.9), (-0.1, 0.8)):
                    self._cell(cr, ox, oy, fx + dx, fy + dy, 1.2, 1.2, "#ff9eb0")
                self._cell(cr, ox, oy, fx, fy, 1.1, 1.1, "#ffd166")
            elif bond >= 3:
                self._cell(cr, ox, oy, sx - 0.1 + st, sy - 4.8, 1.4, 1.4, "#ff9eb0")

        # Arms re-colored with skin (original uses terracotta arm tones; use skin tones)
        aly = 11.5 + self.arm_l_y + by * 0.5
        ary = 11.5 + self.arm_r_y + by * 0.5
        alx = bx0 - 3.8 + self.arm_l_x
        arx = bx0 + 15.8 + self.arm_r_x
        self._cell(cr, ox, oy, alx + 1.0, aly, 3.2, 2.6, sk["body"])
        self._cell(cr, ox, oy, alx, aly + 0.4, 1.8, 2.2, sk["highlight"])
        self._cell(cr, ox, oy, alx + 1.0, aly + 1.8, 2.8, 0.8, sk["shadow"])
        self._cell(cr, ox, oy, arx, ary, 3.2, 2.6, sk["body"])
        self._cell(cr, ox, oy, arx + 2.2, ary + 0.4, 1.8, 2.2, sk["highlight"])
        self._cell(cr, ox, oy, arx + 0.2, ary + 1.8, 2.8, 0.8, sk["shadow"])

        # Blush
        if hovered and not self.sleeping:
            self._cell(cr, ox, oy, ex - 5.2, ey + 2.2, 2.0, 1.1, "#ff9eb0", 0.45)
            self._cell(cr, ox, oy, ex + 3.2, ey + 2.2, 2.0, 1.1, "#ff9eb0", 0.45)
        if self.mood not in ("fail", "carry", "worried"):
            c_col = "#ff7c96" if self.mood in ("love", "pet", "shy") else "#f49f86"
            c_a = 0.95 if self.mood in ("love", "pet", "shy") else 0.88
            self._cell(cr, ox, oy, ex - 5.4, ey + 2.4, 2.3, 1.3, c_col, c_a)
            self._cell(cr, ox, oy, ex + 3.1, ey + 2.4, 2.3, 1.3, c_col, c_a)

        # Eyes (Mochi gets warm rose-brown eyes).
        eye_ink = "#7a3b45" if is_mochi else "#241916"
        if self.sleeping or self.eye_state == "lines":
            self._line(cr, ox, oy, ex - 4.4, ey + 0.8, ex - 2.0, ey + 0.8, eye_ink, 1.0)
            self._line(cr, ox, oy, ex + 2.0, ey + 0.8, ex + 4.4, ey + 0.8, eye_ink, 1.0)
        elif self.mood == "cry":
            self._line(cr, ox, oy, ex - 4.2, ey + 0.3, ex - 2.0, ey + 1.0, eye_ink, 0.9)
            self._line(cr, ox, oy, ex + 2.0, ey + 1.0, ex + 4.2, ey + 0.3, eye_ink, 0.9)
            for tx in (ex - 3.3, ex + 2.6):
                tp = (now * 1.9 + (0.4 if tx > ex else 0.0)) % 1.0
                ty = ey + 1.3 + tp * 4.5
                self._cell(cr, ox, oy, tx, ty, 1.1, 1.5, "#78c6ff", 1.0 - tp * 0.5)
                self._cell(cr, ox, oy, tx + 0.2, ty + 0.2, 0.5, 0.6, "#e6f6ff", 1.0 - tp * 0.5)
        elif self.mood in ("carry", "worried"):
            jx = math.sin(now * 42.0) * 0.25
            jy = math.cos(now * 36.0) * 0.2
            for side in (-3.6, 2.1):
                self._cell(cr, ox, oy, ex + side - 0.2, ey - 0.4, 2.2, 2.8, "#fff7f2")
                self._cell(cr, ox, oy, ex + side + 0.35 + jx, ey + 0.3 + jy, 1.2, 1.6, eye_ink)
                self._cell(cr, ox, oy, ex + side + 0.45, ey + 0.1, 0.55, 0.55, "#ffffff")
            self._line(cr, ox, oy, ex - 4.4, ey - 0.7, ex - 1.9, ey - 1.4, eye_ink, 0.75)
            self._line(cr, ox, oy, ex + 1.9, ey - 1.4, ex + 4.4, ey - 0.7, eye_ink, 0.75)
        elif self.eye_state == "happy":
            for side in (-3.6, 2.4):
                self._cell(cr, ox, oy, ex + side - 0.6, ey + 0.7, 0.9, 0.9, eye_ink)
                self._cell(cr, ox, oy, ex + side + 0.2, ey, 1.0, 0.9, eye_ink)
                self._cell(cr, ox, oy, ex + side + 1.1, ey + 0.7, 0.9, 0.9, eye_ink)
        elif self.eye_state == "closed":
            self._line(cr, ox, oy, ex - 4.2, ey + 1.0, ex - 2.2, ey + 1.0, eye_ink, 0.8)
            self._line(cr, ox, oy, ex + 2.2, ey + 1.0, ex + 4.2, ey + 1.0, eye_ink, 0.8)
        else:
            is_blink = (not reduced) and self.mood == "calm" and (now % 6.2) < 0.14
            if is_blink:
                self._line(cr, ox, oy, ex - 4.2, ey + 1.0, ex - 2.2, ey + 1.0, eye_ink, 0.85)
                self._line(cr, ox, oy, ex + 2.2, ey + 1.0, ex + 4.2, ey + 1.0, eye_ink, 0.85)
            else:
                for side in (-3.6, 2.2):
                    self._cell(cr, ox, oy, ex + side, ey - 0.3, 1.8, 2.6, eye_ink)
                    self._cell(cr, ox, oy, ex + side + 0.2, ey - 0.1, 0.7, 0.7, "#fff7f2")
            if self.mood == "thinking":
                self._line(cr, ox, oy, ex - 4.0, ey - 1.1, ex - 1.8, ey - 0.8, eye_ink, 0.7)
                self._line(cr, ox, oy, ex + 2.0, ey - 1.3, ex + 4.2, ey - 1.5, eye_ink, 0.7)

        # Mouth
        if self.sleeping or self.mood == "sleep":
            self._cell(cr, ox, oy, ex - 0.5, ey + 2.8, 1.2, 1.2, "#241916")
        elif self.mood == "yawn":
            self._cell(cr, ox, oy, ex - 1.1, ey + 2.1, 2.2, 2.4, "#241916")
            self._cell(cr, ox, oy, ex - 0.6, ey + 2.9, 1.2, 1.2, "#f26d7d")
        elif self.mood == "cry":
            jy = math.sin(now * 24.0) * 0.2
            self._cell(cr, ox, oy, ex - 1.6, ey + 3.1 + jy, 0.9, 0.8, "#241916")
            self._cell(cr, ox, oy, ex - 0.8, ey + 2.4 + jy, 1.8, 0.8, "#241916")
            self._cell(cr, ox, oy, ex + 0.9, ey + 3.1 + jy, 0.9, 0.8, "#241916")
        elif self.mood in ("carry", "worried"):
            self._cell(cr, ox, oy, ex - 1.8, ey + 3.0, 0.9, 0.8, "#241916")
            self._cell(cr, ox, oy, ex - 0.9, ey + 2.3, 1.8, 0.9, "#241916")
            self._cell(cr, ox, oy, ex + 0.9, ey + 3.0, 0.9, 0.8, "#241916")
        elif self.mood == "thinking":
            self._cell(cr, ox, oy, ex + 0.2, ey + 2.7, 1.5, 0.8, "#241916")
        elif self.mood in ("love", "pet", "shy"):
            self._cell(cr, ox, oy, ex - 1.8, ey + 2.3, 0.9, 0.8, "#241916")
            self._cell(cr, ox, oy, ex - 1.0, ey + 2.8, 1.0, 0.8, "#241916")
            self._cell(cr, ox, oy, ex + 0.1, ey + 2.8, 1.0, 0.8, "#241916")
            self._cell(cr, ox, oy, ex + 1.0, ey + 2.3, 0.9, 0.8, "#241916")
        elif self.mood in ("cheer", "dance", "berry", "wake"):
            self._cell(cr, ox, oy, ex - 1.8, ey + 2.2, 0.9, 0.9, "#241916")
            self._cell(cr, ox, oy, ex - 1.0, ey + 2.8, 2.2, 1.1, "#241916")
            self._cell(cr, ox, oy, ex + 1.1, ey + 2.2, 0.9, 0.9, "#241916")
            self._cell(cr, ox, oy, ex - 0.5, ey + 3.2, 1.2, 0.8, "#f26d7d")
        else:
            self._cell(cr, ox, oy, ex - 1.5, ey + 2.4, 0.8, 0.8, "#241916")
            self._cell(cr, ox, oy, ex - 0.7, ey + 2.9, 1.6, 0.8, "#241916")
            self._cell(cr, ox, oy, ex + 0.9, ey + 2.4, 0.8, 0.8, "#241916")

        # Mochi tiny fangs on happy/calm expressions.
        if (is_mochi and not self.sleeping and self.mood not in ("sleep", "cry", "carry", "worried", "yawn", "thinking")):
            self._cell(cr, ox, oy, ex - 2.3, ey + 2.7, 0.7, 0.8, "#fff7f2")
            self._cell(cr, ox, oy, ex + 1.6, ey + 2.7, 0.7, 0.8, "#fff7f2")

        # Berry
        if self.mood == "berry":
            self._cell(cr, ox, oy, ex - 1.6, by0 + 6.4, 3.2, 2.8, "#e04f5f")
            self._cell(cr, ox, oy, ex - 1.0, by0 + 6.8, 0.9, 0.9, "#ff9aa6")
            self._cell(cr, ox, oy, ex - 0.6, by0 + 5.5, 1.8, 1.0, "#7ad18a")

        # Sweat drop / "!" when carried or worried
        if self.mood in ("carry", "worried") and not reduced:
            sp = (now * 1.8) % 1.0
            sy_drop = by0 + 0.8 + sp * 3.8
            sa = 1.0 - sp * 0.6
            self._cell(cr, ox, oy, bx0 + 13.8, sy_drop, 1.3, 1.8, "#9bd8ff", sa)
            self._cell(cr, ox, oy, bx0 + 14.1, sy_drop - 0.7, 0.7, 0.8, "#e8f7ff", sa)
            if self.mood == "carry":
                self._cell(cr, ox, oy, bx0 + 14.0, by0 - 5.0, 1.1, 2.5, "#ffd166", 0.95)
                self._cell(cr, ox, oy, bx0 + 14.0, by0 - 1.8, 1.1, 1.0, "#ffd166", 0.95)

        # Weather props
        weather = env.get("weather") or {}
        w_desc = str(weather.get("desc") or "").lower()
        wt = weather.get("temp")
        if any(k in w_desc for k in ("rain", "drizzle", "shower", "thunderstorm")) and self.mood != "carry":
            self._line(cr, ox, oy, bx0 + 13.5, by0 + 3.0, bx0 + 13.5, by0 - 6.5, "#5a7d64", 0.9)
            self._cell(cr, ox, oy, bx0 + 5.5, by0 - 8.0, 14.0, 2.2, "#4d9b5c", 0.92)
            self._cell(cr, ox, oy, bx0 + 7.5, by0 - 9.4, 10.0, 1.8, "#7ad18a", 0.92)

        # Focus study book
        if env.get("focus_running") and not self.sleeping and self.mood != "carry":
            self._cell(cr, ox, oy, bx0 + 4.0, by0 + 7.4, 8.0, 2.8, "#6d4c41", 0.95)
            self._cell(cr, ox, oy, bx0 + 4.4, by0 + 7.1, 3.3, 2.4, "#f5ebd6", 0.98)
            self._cell(cr, ox, oy, bx0 + 8.3, by0 + 7.1, 3.3, 2.4, "#f5ebd6", 0.98)

        # Thinking bubbles
        if self.mood == "thinking" and not reduced:
            self._cell(cr, ox, oy, bx0 + 13.8, by0 - 2.4, 1.1, 1.1, "#dff5e7", 0.8)
            self._cell(cr, ox, oy, bx0 + 15.2, by0 - 4.4, 1.5, 1.5, "#dff5e7", 0.88)
            self._cell(cr, ox, oy, bx0 + 16.4, by0 - 8.2, 6.2, 3.2, "#e6f7ec", 0.92)
            active_dot = int(now * 3.2) % 3
            for i in range(3):
                dy = -0.6 if i == active_dot else 0.0
                self._cell(cr, ox, oy, bx0 + 17.2 + i * 1.7, by0 - 7.1 + dy, 0.9, 0.9, "#3a664b", 0.95)

        # Running dust
        if self.mood == "run" and not reduced:
            dp = (now * 3.0) % 1.0
            dx = bx0 + (2.0 if self.facing > 0 else 14.0) - self.facing * dp * 6.0
            dy = 18.5 - dp * 2.5
            da = (1.0 - dp) * 0.7
            self._cell(cr, ox, oy, dx, dy, 2.2, 1.6, "#e8ece9", da)
            self._cell(cr, ox, oy, dx - self.facing * 2.2, dy + 0.6, 1.4, 1.2, "#e8ece9", da * 0.7)

        # Hearts
        if self.mood in ("love", "pet") and not reduced:
            for h_off, h_x in ((0.0, -3.2), (0.38, 2.6), (0.7, 0.0)):
                hp = ((now * 0.9) + h_off) % 1.0
                hy = by0 - 3.5 - hp * 8.5
                hx = ex + h_x + math.sin(hp * math.pi * 2) * 1.1
                ha = math.sin(hp * math.pi) * 0.95
                hc = "#ff9eb0" if h_off > 0.3 else "#f26d7d"
                self._cell(cr, ox, oy, hx - 1.1, hy, 1.2, 1.2, hc, ha)
                self._cell(cr, ox, oy, hx + 0.4, hy, 1.2, 1.2, hc, ha)
                self._cell(cr, ox, oy, hx - 0.35, hy + 0.9, 1.2, 1.2, hc, ha)

        # Music notes + headphones
        if self.mood == "dance" and not reduced:
            if env.get("playing"):
                self._cell(cr, ox, oy, bx0 + 1.0, by0 - 0.6, 14.0, 0.9, "#394a41")
                self._cell(cr, ox, oy, bx0 - 0.6, by0 + 1.6, 1.8, 3.8, "#7ad18a")
                self._cell(cr, ox, oy, bx0 + 14.8, by0 + 1.6, 1.8, 3.8, "#7ad18a")
            p1 = (now * 0.9) % 1.0
            p2 = ((now * 0.9) + 0.5) % 1.0
            for phase, nx in ((p1, bx0 - 1.5), (p2, bx0 + 15.5)):
                ny = by0 - 2.0 - phase * 9.0
                na = math.sin(phase * math.pi)
                self._cell(cr, ox, oy, nx, ny, 1.1, 3.2, "#a8e6cf", na)
                self._cell(cr, ox, oy, nx + 1.0, ny, 1.8, 1.0, "#a8e6cf", na)
                self._cell(cr, ox, oy, nx - 0.9, ny + 2.2, 1.9, 1.4, "#a8e6cf", na)

        # Weather-reactive props (umbrella/rain, sunglasses, scarf)
        if weather and not self.sleeping and self.mood not in ("carry", "sleep"):
            wd = w_desc
            if any(k in wd for k in ("rain", "drizzle", "shower", "storm", "thunder")):
                self._cell(cr, ox, oy, arx + 1.6, ary - 7.5, 0.8, 9.2, "#8b6f56")
                self._cell(cr, ox, oy, arx - 2.5, ary - 9.2, 9.0, 2.0, "#4d9b5c")
                self._cell(cr, ox, oy, arx - 1.2, ary - 10.4, 6.4, 1.4, "#7ad18a")
                if not reduced:
                    for rx, r_off in ((bx0 - 2, 0.0), (bx0 + 17, 0.45), (bx0 + 6, 0.75)):
                        rp = (now * 1.6 + r_off) % 1.0
                        self._cell(cr, ox, oy, rx, by0 - 10 + rp * 20, 0.6, 1.4, "#9bd8ff", 0.75 * (1 - rp))
            elif (isinstance(wt, (int, float)) and wt >= 28) or (any(k in wd for k in ("clear", "sun")) and 7 <= hr <= 18):
                if self.eye_state == "open" and self.mood not in ("carry", "worried"):
                    self._cell(cr, ox, oy, ex - 4.4, ey - 0.3, 3.1, 1.8, "#1e2823")
                    self._cell(cr, ox, oy, ex + 1.3, ey - 0.3, 3.1, 1.8, "#1e2823")
                    self._cell(cr, ox, oy, ex - 1.3, ey + 0.1, 2.6, 0.7, "#394a41")
                    self._cell(cr, ox, oy, ex - 3.8, ey, 0.9, 0.6, "#7ad18a")
                    self._cell(cr, ox, oy, ex + 1.9, ey, 0.9, 0.6, "#7ad18a")
            elif (isinstance(wt, (int, float)) and wt <= 15) or any(k in wd for k in ("cold", "snow", "fog", "mist")):
                self._cell(cr, ox, oy, bx0 + 1.2, by0 + 6.8, 13.6, 1.7, "#e05a6d")
                self._cell(cr, ox, oy, bx0 + 10.8, by0 + 8.2, 2.2, 2.8, "#f49f86")

        # Confetti
        if self.confetti_until and now < self.confetti_until and not reduced:
            p = 1.0 - (self.confetti_until - now) / 1.6
            cols = ["#7ad18a", "#ffd166", "#ff7c96", "#9bd8ff", "#a8e6cf", "#ec9677"]
            for i in range(6):
                ang = (i / 6.0) * math.pi * 2 + p * 2.0
                rad = 4.0 + p * 12.0
                cx = bx0 + 8.0 + math.cos(ang) * rad
                cy = by0 + 2.0 - math.sin(ang) * rad * 0.6 - p * 4.0
                self._cell(cr, ox, oy, cx, cy, 1.2, 1.2, cols[i % len(cols)], max(0.0, 1.0 - p))

        # High CPU steam
        if (env.get("cpu") or 0) >= 80 and not self.sleeping and not reduced:
            sp = (now * 1.2) % 1.0
            self._cell(cr, ox, oy, bx0 + 2.0, by0 - 2.0 - sp * 6.0, 1.5, 1.2, "#f49f86", (1.0 - sp) * 0.7)

        # Fireflies
        if mc.get("show_fireflies") and self.mood in ("calm", "approach") and not reduced:
            fp = (now * 0.35) % 1.0
            fx = bx0 + 8.0 + math.sin(now * 1.7) * 11.0
            fy = by0 - 3.0 + math.cos(now * 2.3) * 3.5
            fa = 0.35 + 0.45 * math.sin(fp * math.pi * 2)
            ff_col = "#ffd166" if (hr >= 19 or hr < 6) else "#b5f0c0"
            self._cell(cr, ox, oy, fx, fy, 1.0, 1.0, ff_col, fa)
            self._cell(cr, ox, oy, fx + 0.25, fy + 0.25, 0.5, 0.5, "#ffffff", fa)

        # Sleep bubble + Zzz
        if self.sleeping or self.mood == "sleep":
            cycle = (now * 0.55) % 1.0
            radius = (1.7 + math.sin(cycle * math.pi) * 2.5) * 2
            bx = (ex + 1.2) * 2 + radius * 0.65
            by_px = (ey + 3.2) * 2
            cr.arc(bx, by_px, radius, 0, math.pi * 2)
            cr.set_source_rgba(0.81, 0.91, 0.86, 0.66)
            cr.fill_preserve()
            cr.set_source_rgba(1, 1, 1, 0.88)
            cr.set_line_width(1.5)
            cr.stroke()
            cr.arc(bx - radius * 0.35, by_px - radius * 0.35, max(1.5, radius * 0.22), 0, math.pi * 2)
            cr.set_source_rgba(1, 1, 1, 0.92)
            cr.fill()
            if not reduced:
                for z_off, z_scale in ((0.0, 1.0), (0.45, 0.75)):
                    zp = (now * 0.45 + z_off) % 1.0
                    zx = bx0 + 14.5 + math.sin(zp * math.pi * 2) * 1.2 + z_off * 2.0
                    zy = by0 - 2.0 - zp * 10.0
                    za = math.sin(zp * math.pi) * 0.95
                    zw = 2.8 * z_scale
                    self._cell(cr, ox, oy, zx, zy, zw, 0.8, "#cfe3d6", za)
                    self._line(cr, ox, oy, zx + zw - 0.3, zy + 0.6, zx + 0.3, zy + zw - 0.3, "#cfe3d6", 0.8, za)
                    self._cell(cr, ox, oy, zx, zy + zw - 0.3, zw, 0.8, "#cfe3d6", za)

        # Thought bubble pill
        if mc.get("show_thought_bubbles", True) and self.thought_text and now < self.thought_until:
            fade = min(1.0, (self.thought_until - now) / 0.8)
            cr.save()
            cr.select_font_face("Sans", 0, 1)
            cr.set_font_size(10.5)
            ext = cr.text_extents(self.thought_text)
            pw = min(190.0, ext.width + 18.0)
            ph = 21.0
            px = max(4.0, min(200.0 - pw - 4.0, round(ox + 32 - pw / 2)))
            py = max(4.0, round(oy - 16))
            r = 8.0
            cr.new_sub_path()
            cr.arc(px + pw - r, py + r, r, -math.pi / 2, 0)
            cr.arc(px + pw - r, py + ph - r, r, 0, math.pi / 2)
            cr.arc(px + r, py + ph - r, r, math.pi / 2, math.pi)
            cr.arc(px + r, py + r, r, math.pi, math.pi * 1.5)
            cr.close_path()
            cr.set_source_rgba(0.09, 0.15, 0.12, 0.88 * fade)
            cr.fill_preserve()
            cr.set_source_rgba(0.48, 0.82, 0.54, 0.75 * fade)
            cr.set_line_width(1.0)
            cr.stroke()
            cr.set_source_rgba(0.92, 0.97, 0.94, 0.96 * fade)
            cr.move_to(px + max(8.0, (pw - ext.width) / 2), py + 14.5)
            cr.show_text(self.thought_text)
            cr.restore()

        cr.restore()
