"""Pure QPainter vector rendering for aircraft, effects, projectiles, and tray icon."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
)

from .config import AircraftKind, JET_LIVERIES
from .entities import Aircraft, Particle, Projectile, TrailPoint
from .simulation import SimulationEngine


def _qcolor(rgb: tuple[int, int, int], alpha: int = 255) -> QColor:
    return QColor(rgb[0], rgb[1], rgb[2], max(0, min(255, alpha)))


def _in_viewport(x: float, y: float, vp: QRect, pad: float = 160.0) -> bool:
    return (
        vp.x() - pad <= x <= vp.x() + vp.width() + pad
        and vp.y() - pad <= y <= vp.y() + vp.height() + pad
    )


def render_scene(painter: QPainter, sim: SimulationEngine, viewport_rect: QRect) -> None:
    """Render all simulation entities onto painter in global screen coordinates."""
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setOpacity(sim.settings.opacity)

    scale = sim.settings.scale
    show_fx = sim.settings.show_effects

    # 1. Targeting reticle around cursor
    if show_fx and sim.reticle.active:
        if _in_viewport(sim.reticle.x, sim.reticle.y, viewport_rect, pad=100.0):
            _draw_reticle(painter, sim, scale)

    # 2. Soft drop shadows
    if show_fx:
        for craft in sim.aircraft:
            if _in_viewport(craft.x, craft.y, viewport_rect):
                _draw_aircraft_shadow(painter, craft, scale)

    # 3. Wingtip contrails & background smoke particles
    if show_fx:
        for craft in sim.aircraft:
            if craft.left_trail:
                _draw_trail(painter, craft.left_trail, scale)
            if craft.right_trail:
                _draw_trail(painter, craft.right_trail, scale)
        for p in sim.particles:
            if p.kind == "smoke" and _in_viewport(p.x, p.y, viewport_rect):
                _draw_particle(painter, p)

    # 4. Tow cable during cursor snatch carry
    for craft in sim.aircraft:
        if craft.snatch_state == "carrying":
            _draw_snatch_cable(painter, craft, sim.cursor_x, sim.cursor_y, scale)

    # 5. Projectiles (tracers & missiles)
    for proj in sim.projectiles:
        if _in_viewport(proj.x, proj.y, viewport_rect, pad=80.0):
            _draw_projectile(painter, proj, scale)

    # 6. Aircraft vector bodies
    for craft in sim.aircraft:
        if _in_viewport(craft.x, craft.y, viewport_rect):
            _draw_aircraft(painter, craft, scale, show_fx)

    # 7. Foreground particles (muzzle, fire, sparks, rings)
    if show_fx:
        for p in sim.particles:
            if p.kind != "smoke" and _in_viewport(p.x, p.y, viewport_rect):
                _draw_particle(painter, p)

    painter.restore()


def _draw_reticle(painter: QPainter, sim: SimulationEngine, scale: float) -> None:
    r = sim.reticle
    painter.save()
    painter.translate(r.x, r.y)
    painter.rotate(math.degrees(r.angle))

    base_r = (32.0 - 7.0 * r.lock_progress) * max(0.85, scale * 0.9)
    color = QColor(255, 72, 62, 215) if r.locked else QColor(255, 196, 64, 185)
    pen = QPen(color, 1.8)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)

    # Four tactical corner brackets
    bracket = 9.0
    for angle_deg in (0, 90, 180, 270):
        painter.save()
        painter.rotate(angle_deg)
        painter.drawLine(QPointF(base_r - bracket, -base_r), QPointF(base_r, -base_r))
        painter.drawLine(QPointF(base_r, -base_r), QPointF(base_r, -base_r + bracket))
        painter.restore()

    # Lock progress arc
    if r.lock_progress > 0.05:
        arc_pen = QPen(QColor(255, 95, 70, 180), 2.0)
        painter.setPen(arc_pen)
        span = int(360 * 16 * r.lock_progress)
        arc_r = base_r * 0.68
        painter.drawArc(QRectF(-arc_r, -arc_r, arc_r * 2, arc_r * 2), 0, span)

    # Subtle center crosshair
    painter.setPen(QPen(color, 1.2))
    painter.drawLine(QPointF(-6, 0), QPointF(-2, 0))
    painter.drawLine(QPointF(2, 0), QPointF(6, 0))
    painter.drawLine(QPointF(0, -6), QPointF(0, -2))
    painter.drawLine(QPointF(0, 2), QPointF(0, 6))
    painter.restore()


def _draw_trail(painter: QPainter, points: object, scale: float) -> None:
    pts = list(points)  # type: ignore[arg-type]
    if len(pts) < 2:
        return
    painter.save()
    for i in range(1, len(pts)):
        p0: TrailPoint = pts[i - 1]
        p1: TrailPoint = pts[i]
        life = max(0.0, 1.0 - p1.age / p1.max_age)
        alpha = int(145 * life * life * p1.alpha_scale)
        if alpha <= 2:
            continue
        width = max(0.8, (1.1 + 1.4 * life) * scale)
        pen = QPen(QColor(235, 244, 255, alpha), width, Qt.SolidLine, Qt.RoundCap)
        painter.setPen(pen)
        painter.drawLine(QPointF(p0.x, p0.y), QPointF(p1.x, p1.y))
    painter.restore()


def _draw_snatch_cable(
    painter: QPainter, craft: Aircraft, cx: float, cy: float, scale: float
) -> None:
    painter.save()
    attach_x = craft.x - math.cos(craft.heading) * (8.0 * scale)
    attach_y = craft.y - math.sin(craft.heading) * (8.0 * scale)

    glow_pen = QPen(QColor(90, 215, 255, 130), 4.0 * scale, Qt.SolidLine, Qt.RoundCap)
    painter.setPen(glow_pen)
    painter.drawLine(QPointF(attach_x, attach_y), QPointF(cx, cy))

    core_pen = QPen(QColor(235, 248, 255, 235), 1.6 * scale, Qt.SolidLine, Qt.RoundCap)
    painter.setPen(core_pen)
    painter.drawLine(QPointF(attach_x, attach_y), QPointF(cx, cy))

    # Grapple ring around cursor
    painter.setPen(QPen(QColor(255, 210, 80, 230), 2.0 * scale))
    painter.setBrush(QColor(255, 210, 80, 55))
    r = 9.0 * scale
    painter.drawEllipse(QPointF(cx, cy), r, r)
    painter.restore()


def _draw_projectile(painter: QPainter, proj: Projectile, scale: float) -> None:
    painter.save()
    painter.translate(proj.x, proj.y)
    painter.rotate(math.degrees(proj.heading))
    painter.scale(scale, scale)

    if proj.kind == "tracer":
        grad = QLinearGradient(-18, 0, 6, 0)
        grad.setColorAt(0.0, QColor(255, 140, 30, 0))
        grad.setColorAt(0.6, QColor(255, 215, 90, 210))
        grad.setColorAt(1.0, QColor(255, 255, 230, 255))
        painter.setPen(QPen(QBrush(grad), 2.6, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(QPointF(-18, 0), QPointF(6, 0))
    else:
        # Mini-missile body
        # Exhaust flame
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 155, 40, 225))
        painter.drawPolygon(
            QPolygonF([QPointF(-7, -2.1), QPointF(-15, 0), QPointF(-7, 2.1)])
        )
        # Body
        painter.setBrush(QColor(235, 238, 244, 255))
        painter.setPen(QPen(QColor(55, 62, 72, 220), 0.7))
        painter.drawRoundedRect(QRectF(-7, -1.8, 12, 3.6), 1.0, 1.0)
        # Tail fins
        painter.setBrush(QColor(80, 90, 105, 255))
        painter.drawPolygon(
            QPolygonF([QPointF(-7, -1.8), QPointF(-9.5, -4.5), QPointF(-4.5, -1.8)])
        )
        painter.drawPolygon(
            QPolygonF([QPointF(-7, 1.8), QPointF(-9.5, 4.5), QPointF(-4.5, 1.8)])
        )
        # Warhead tip
        painter.setBrush(QColor(225, 58, 48, 255))
        painter.drawPolygon(
            QPolygonF([QPointF(5, -1.8), QPointF(9.5, 0), QPointF(5, 1.8)])
        )

    painter.restore()


def _draw_particle(painter: QPainter, p: Particle) -> None:
    t = max(0.0, min(1.0, p.age / max(1e-4, p.max_age)))
    alpha = int(p.color_rgba[3] * (1.0 - t))
    if alpha <= 2:
        return
    radius = p.size + (p.end_size - p.size) * t
    color = QColor(p.color_rgba[0], p.color_rgba[1], p.color_rgba[2], alpha)

    painter.save()
    if p.kind == "ring":
        painter.setPen(QPen(color, max(1.2, 3.2 * (1.0 - t))))
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(QPointF(p.x, p.y), radius, radius)
    else:
        painter.setPen(Qt.NoPen)
        painter.setBrush(color)
        painter.drawEllipse(QPointF(p.x, p.y), radius, radius)
    painter.restore()


def _draw_aircraft_shadow(painter: QPainter, craft: Aircraft, scale: float) -> None:
    offset = 18.0 * craft.altitude * scale
    painter.save()
    painter.translate(craft.x + offset, craft.y + offset * 1.15)
    painter.rotate(math.degrees(craft.heading))
    bank_squash = 1.0 - abs(craft.bank) * 0.22
    painter.scale(scale * 0.96, scale * 0.96 * bank_squash)

    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(12, 16, 24, 52))
    if craft.kind == AircraftKind.FIGHTER_JET:
        painter.drawPolygon(_jet_silhouette())
    elif craft.kind == AircraftKind.PROP_PLANE:
        painter.drawPolygon(_prop_wing_silhouette())
        painter.drawEllipse(QRectF(-19, -4.5, 38, 9))
    else:
        painter.drawEllipse(QRectF(-17, -6.5, 30, 13))
        painter.drawRect(QRectF(-28, -2.0, 15, 4.0))
        painter.drawEllipse(QPointF(1, 0), 22, 22)
    painter.restore()


def _draw_aircraft(
    painter: QPainter, craft: Aircraft, scale: float, show_fx: bool
) -> None:
    alt_scale = scale * (0.94 + 0.06 * craft.altitude)
    painter.save()
    painter.translate(craft.x, craft.y)
    painter.rotate(math.degrees(craft.heading))
    bank_squash = 1.0 - abs(craft.bank) * 0.22
    painter.scale(alt_scale, alt_scale * bank_squash)

    if craft.kind == AircraftKind.FIGHTER_JET:
        _draw_fighter_jet(painter, craft, show_fx)
    elif craft.kind == AircraftKind.PROP_PLANE:
        _draw_prop_plane(painter, craft, show_fx)
    else:
        _draw_helicopter(painter, craft, show_fx)

    painter.restore()


def _jet_silhouette() -> QPolygonF:
    return QPolygonF(
        [
            QPointF(26, 0),
            QPointF(14, 4.2),
            QPointF(5, 5.5),
            QPointF(-8, 20),
            QPointF(-14, 20),
            QPointF(-12, 6.2),
            QPointF(-19, 11.5),
            QPointF(-24, 11.5),
            QPointF(-22, 4.0),
            QPointF(-24, 2.2),
            QPointF(-24, -2.2),
            QPointF(-22, -4.0),
            QPointF(-24, -11.5),
            QPointF(-19, -11.5),
            QPointF(-12, -6.2),
            QPointF(-14, -20),
            QPointF(-8, -20),
            QPointF(5, -5.5),
            QPointF(14, -4.2),
        ]
    )


def _draw_fighter_jet(painter: QPainter, craft: Aircraft, show_fx: bool) -> None:
    liv = craft.livery
    outline = QPen(QColor(22, 26, 34, 230), 1.15, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)

    # Twin afterburner plumes behind nozzles
    if show_fx and craft.afterburner > 0.12:
        flicker = 0.85 + 0.22 * math.sin(craft.prop_angle * 1.7 + craft.uid)
        flame_len = (10.0 + 14.0 * craft.afterburner) * flicker
        for ny in (-2.5, 2.5):
            grad = QLinearGradient(-23, ny, -23 - flame_len, ny)
            grad.setColorAt(0.0, QColor(220, 245, 255, 245))
            grad.setColorAt(0.38, _qcolor(liv.glow, 220))
            grad.setColorAt(1.0, _qcolor(liv.glow, 0))
            painter.setPen(Qt.NoPen)
            painter.setBrush(grad)
            painter.drawPolygon(
                QPolygonF(
                    [
                        QPointF(-23, ny - 2.0),
                        QPointF(-23 - flame_len, ny),
                        QPointF(-23, ny + 2.0),
                    ]
                )
            )

    # Main delta/swept hull
    painter.setPen(outline)
    painter.setBrush(_qcolor(liv.primary))
    painter.drawPolygon(_jet_silhouette())

    # Wing leading-edge accent stripes
    painter.setPen(Qt.NoPen)
    painter.setBrush(_qcolor(liv.accent))
    for sign in (-1, 1):
        painter.drawPolygon(
            QPolygonF(
                [
                    QPointF(2, sign * 5.6),
                    QPointF(-9, sign * 18.8),
                    QPointF(-12, sign * 18.8),
                    QPointF(-2, sign * 5.8),
                ]
            )
        )

    # Twin engine nacelles & spine shading
    painter.setBrush(_qcolor(liv.secondary))
    painter.drawRoundedRect(QRectF(-23, -4.4, 15, 3.0), 1.2, 1.2)
    painter.drawRoundedRect(QRectF(-23, 1.4, 15, 3.0), 1.2, 1.2)

    # Vertical stabilizers (slight bank parallax)
    bank_shift = craft.bank * 1.8
    painter.setBrush(_qcolor(liv.trim, 235))
    painter.setPen(QPen(QColor(22, 26, 34, 190), 0.9))
    for sign in (-1, 1):
        painter.drawPolygon(
            QPolygonF(
                [
                    QPointF(-13, sign * 3.2),
                    QPointF(-22, sign * 6.0 + bank_shift),
                    QPointF(-23, sign * 4.2 + bank_shift * 0.5),
                    QPointF(-16, sign * 2.5),
                ]
            )
        )

    # Glossy cockpit canopy
    canopy_grad = QLinearGradient(2, -3, 16, 3)
    canopy_grad.setColorAt(0.0, _qcolor(liv.canopy))
    canopy_grad.setColorAt(1.0, QColor(18, 42, 74))
    painter.setBrush(canopy_grad)
    painter.setPen(QPen(QColor(18, 24, 34), 0.9))
    painter.drawEllipse(QRectF(2.5, -2.7, 13.5, 5.4))

    # Canopy specular highlight
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(235, 248, 255, 165))
    painter.drawEllipse(QRectF(6.5, -1.6, 6.0, 1.7))

    # Wingtip navigation lights (port red, starboard green)
    _draw_nav_lights(painter, craft, x=-11.5, y=19.8)


def _prop_wing_silhouette() -> QPolygonF:
    return QPolygonF(
        [
            QPointF(9, -2.5),
            QPointF(5, -21),
            QPointF(-1.5, -21.5),
            QPointF(-5, -3.5),
            QPointF(-5, 3.5),
            QPointF(-1.5, 21.5),
            QPointF(5, 21),
            QPointF(9, 2.5),
        ]
    )


def _draw_prop_plane(painter: QPainter, craft: Aircraft, show_fx: bool) -> None:
    liv = craft.livery
    outline = QPen(QColor(24, 24, 30, 230), 1.15, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)

    # Main elliptical wings
    painter.setPen(outline)
    painter.setBrush(_qcolor(liv.primary))
    painter.drawPolygon(_prop_wing_silhouette())

    # Wing accent stripes & roundels
    painter.setPen(Qt.NoPen)
    painter.setBrush(_qcolor(liv.accent))
    for sign in (-1, 1):
        painter.drawRoundedRect(QRectF(0.5, sign * 12.0 - 2.2, 5.0, 4.4), 1.0, 1.0)
        painter.setBrush(_qcolor(liv.trim))
        painter.drawEllipse(QPointF(2.8, sign * 15.5), 2.7, 2.7)
        painter.setBrush(_qcolor(liv.accent))
        painter.drawEllipse(QPointF(2.8, sign * 15.5), 1.3, 1.3)

    # Tailplane
    painter.setPen(outline)
    painter.setBrush(_qcolor(liv.secondary))
    painter.drawPolygon(
        QPolygonF(
            [
                QPointF(-13, -1.8),
                QPointF(-17.5, -8.5),
                QPointF(-20.5, -8.0),
                QPointF(-19.5, 0),
                QPointF(-20.5, 8.0),
                QPointF(-17.5, 8.5),
                QPointF(-13, 1.8),
            ]
        )
    )

    # Fuselage
    painter.setBrush(_qcolor(liv.primary))
    painter.drawEllipse(QRectF(-20, -4.3, 37, 8.6))

    # Nose cowling stripe
    painter.setPen(Qt.NoPen)
    painter.setBrush(_qcolor(liv.accent))
    painter.drawChord(QRectF(9, -4.1, 8.5, 8.2), -75 * 16, 150 * 16)

    # Bubble canopy
    painter.setPen(QPen(QColor(25, 30, 38), 0.9))
    painter.setBrush(_qcolor(liv.canopy))
    painter.drawEllipse(QRectF(-5.5, -2.6, 10.5, 5.2))
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(240, 250, 255, 165))
    painter.drawEllipse(QRectF(-2.0, -1.5, 4.8, 1.5))

    # Rudder fin
    painter.setPen(QPen(QColor(25, 30, 38), 0.8))
    painter.setBrush(_qcolor(liv.trim))
    painter.drawRoundedRect(QRectF(-20.5, -1.0 + craft.bank * 1.1, 6.5, 2.0), 0.8, 0.8)

    # Spinning propeller disc + blades at nose
    prop_x = 18.5
    if show_fx:
        painter.setPen(QPen(_qcolor(liv.glow, 110), 1.0))
        painter.setBrush(QColor(225, 238, 250, 52))
        painter.drawEllipse(QPointF(prop_x, 0), 2.5, 10.5)

    blade_span = 9.8 * math.cos(craft.prop_angle)
    painter.setPen(QPen(QColor(42, 46, 54, 230), 2.0, Qt.SolidLine, Qt.RoundCap))
    painter.drawLine(QPointF(prop_x, -blade_span), QPointF(prop_x, blade_span))
    painter.setPen(Qt.NoPen)
    painter.setBrush(_qcolor(liv.accent))
    painter.drawEllipse(QPointF(prop_x, 0), 2.2, 2.2)

    _draw_nav_lights(painter, craft, x=1.5, y=21.2)


def _draw_helicopter(painter: QPainter, craft: Aircraft, show_fx: bool) -> None:
    liv = craft.livery
    outline = QPen(QColor(20, 24, 28, 235), 1.15, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)

    # Slight forward tilt effect on fuselage when moving fast
    pitch_shift = craft.pitch * 2.0

    # Landing skids / side stub weapon wings
    painter.setPen(outline)
    painter.setBrush(_qcolor(liv.secondary))
    for sign in (-1, 1):
        # Stub wing + rocket pod
        painter.drawPolygon(
            QPolygonF(
                [
                    QPointF(4 + pitch_shift, sign * 4.5),
                    QPointF(-2 + pitch_shift, sign * 13.5),
                    QPointF(-6 + pitch_shift, sign * 13.0),
                    QPointF(-4 + pitch_shift, sign * 4.5),
                ]
            )
        )
        painter.setBrush(_qcolor(liv.accent))
        painter.drawRoundedRect(QRectF(-4 + pitch_shift, sign * 10.5 - 1.8, 7.5, 3.6), 1.0, 1.0)
        painter.setBrush(_qcolor(liv.secondary))

    # Tail boom + horizontal stabilizer
    painter.setPen(outline)
    painter.setBrush(_qcolor(liv.secondary))
    painter.drawPolygon(
        QPolygonF(
            [
                QPointF(-8, -3.2),
                QPointF(-29, -1.4),
                QPointF(-29, 1.4),
                QPointF(-8, 3.2),
            ]
        )
    )
    painter.drawRoundedRect(QRectF(-25.5, -6.5, 3.8, 13.0), 1.0, 1.0)

    # Spinning tail rotor blur
    tail_blur = 3.6 * abs(math.sin(craft.rotor_angle * 1.9)) + 1.2
    painter.setPen(QPen(QColor(220, 230, 240, 190), 1.6, Qt.SolidLine, Qt.RoundCap))
    painter.drawLine(QPointF(-28.5, -tail_blur), QPointF(-28.5, tail_blur))

    # Main fuselage
    painter.setPen(outline)
    painter.setBrush(_qcolor(liv.primary))
    painter.drawEllipse(QRectF(-12 + pitch_shift, -6.2, 27, 12.4))

    # Trim stripe
    painter.setPen(Qt.NoPen)
    painter.setBrush(_qcolor(liv.trim, 210))
    painter.drawRoundedRect(QRectF(-9 + pitch_shift, -1.1, 14, 2.2), 1.0, 1.0)

    # Tandem armored canopy
    canopy_grad = QLinearGradient(2, -3.5, 14, 3.5)
    canopy_grad.setColorAt(0.0, _qcolor(liv.canopy))
    canopy_grad.setColorAt(1.0, QColor(16, 40, 62))
    painter.setPen(QPen(QColor(20, 26, 34), 0.9))
    painter.setBrush(canopy_grad)
    painter.drawEllipse(QRectF(1.5 + pitch_shift, -3.6, 12.2, 7.2))
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(235, 248, 255, 165))
    painter.drawEllipse(QRectF(5.0 + pitch_shift, -2.2, 5.5, 2.0))

    # Main 4-blade rotor assembly
    hub_x = 0.5 + pitch_shift * 0.5
    rotor_r = 24.5

    if show_fx:
        disc_grad = QRadialGradient(hub_x, 0, rotor_r)
        disc_grad.setColorAt(0.0, QColor(200, 215, 230, 12))
        disc_grad.setColorAt(0.75, QColor(200, 215, 230, 38))
        disc_grad.setColorAt(1.0, QColor(225, 238, 250, 75))
        painter.setPen(QPen(QColor(225, 235, 245, 75), 1.0))
        painter.setBrush(disc_grad)
        painter.drawEllipse(QPointF(hub_x, 0), rotor_r, rotor_r)

    painter.save()
    painter.translate(hub_x, 0)
    painter.rotate(math.degrees(craft.rotor_angle))
    for _ in range(4):
        painter.rotate(90)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(34, 38, 46, 215))
        painter.drawRoundedRect(QRectF(2.5, -1.25, rotor_r - 2.5, 2.5), 0.8, 0.8)
        painter.setBrush(_qcolor(liv.accent, 230))
        painter.drawRect(QRectF(rotor_r - 3.6, -1.25, 2.6, 2.5))
    painter.restore()

    # Rotor hub cap
    painter.setPen(QPen(QColor(20, 24, 30), 0.9))
    painter.setBrush(_qcolor(liv.trim))
    painter.drawEllipse(QPointF(hub_x, 0), 3.1, 3.1)

    _draw_nav_lights(painter, craft, x=-3.5 + pitch_shift, y=13.2)


def _draw_nav_lights(painter: QPainter, craft: Aircraft, x: float, y: float) -> None:
    blink = 0.55 + 0.45 * math.sin(craft.nav_blink_phase)
    alpha = int(120 + 135 * blink)
    painter.setPen(Qt.NoPen)
    # Port (left, -y) red; Starboard (right, +y) green
    painter.setBrush(QColor(255, 65, 65, alpha))
    painter.drawEllipse(QPointF(x, -y), 1.9, 1.9)
    painter.setBrush(QColor(65, 255, 115, alpha))
    painter.drawEllipse(QPointF(x, y), 1.9, 1.9)


def create_tray_icon() -> QIcon:
    """Render a crisp 64x64 vector fighter-jet badge for the system tray and window."""
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)

    # Dark circular aviation badge
    painter.setPen(QPen(QColor(95, 175, 255, 220), 2.5))
    painter.setBrush(QColor(22, 30, 44, 245))
    painter.drawEllipse(QRectF(3, 3, 58, 58))

    # Stylized jet pointing up-right (-45 deg)
    painter.translate(32, 33)
    painter.rotate(-45)
    painter.scale(0.88, 0.88)

    liv = JET_LIVERIES[0]
    painter.setPen(QPen(QColor(18, 22, 30), 1.4))
    painter.setBrush(_qcolor(liv.primary))
    painter.drawPolygon(_jet_silhouette())

    painter.setPen(Qt.NoPen)
    painter.setBrush(_qcolor(liv.accent))
    for sign in (-1, 1):
        painter.drawPolygon(
            QPolygonF(
                [
                    QPointF(2, sign * 5.6),
                    QPointF(-9, sign * 18.8),
                    QPointF(-12, sign * 18.8),
                    QPointF(-2, sign * 5.8),
                ]
            )
        )
    painter.setBrush(_qcolor(liv.canopy))
    painter.drawEllipse(QRectF(2.5, -2.7, 13.5, 5.4))

    painter.end()
    return QIcon(pixmap)
