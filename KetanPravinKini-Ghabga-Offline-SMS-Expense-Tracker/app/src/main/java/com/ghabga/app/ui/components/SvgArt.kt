package com.ghabga.app.ui.components

import android.content.Context
import android.graphics.Typeface
import android.util.Xml
import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.animation.core.Easing
import androidx.compose.animation.core.LinearEasing
import androidx.compose.foundation.Canvas
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.RoundRect
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.withTransform
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.graphics.vector.PathParser
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.runtime.withFrameNanos
import org.xmlpull.v1.XmlPullParser
import kotlin.math.max
import kotlin.math.min

/**
 * A small, offline SVG renderer for the onboarding illustrations (design handoff in ghabga-design.zip).
 * It supports exactly what those files use: rect / circle / ellipse / path / text, groups, rotate/translate,
 * linear & radial gradients (objectBoundingBox), clip paths, dashes, and the handoff's CSS animations
 * (fl, rise, drift, fall, pop, draw, grow) — all of which animate transform/opacity only.
 */
object SvgArt {
    /** Typefaces for <text>: serif = Fraunces (display), otherwise Inter. */
    fun interface Fonts { fun get(serif: Boolean, weight: Int): Typeface }

    class Doc internal constructor(val width: Float, val height: Float, internal val root: Node)

    internal class Gradient(val linear: Boolean, val v: FloatArray, val stops: Array<Pair<Float, Color>>)

    internal sealed interface Paint {
        data class Solid(val color: Color) : Paint
        class Grad(val g: Gradient) : Paint
        data object None : Paint
    }

    internal sealed interface Op {
        data class Rotate(val deg: Float, val cx: Float, val cy: Float) : Op
        data class Translate(val x: Float, val y: Float) : Op
        data class Scale(val x: Float, val y: Float) : Op
    }

    internal class Anim(val name: String, val dur: Float, val delay: Float, val infinite: Boolean, val easing: Easing, val originBottom: Boolean)

    internal class State(val ty: Float = 0f, val sx: Float = 1f, val sy: Float = 1f, val alpha: Float? = null, val dashOffset: Float? = null)

    internal class Node(
        val children: List<Node> = emptyList(),
        val path: Path? = null,
        val bounds: Rect = Rect.Zero,
        val fill: Paint = Paint.None, val fillOpacity: Float = 1f,
        val stroke: Paint = Paint.None, val strokeOpacity: Float = 1f, val strokeWidth: Float = 1f,
        val cap: StrokeCap = StrokeCap.Butt, val join: StrokeJoin = StrokeJoin.Miter,
        val dash: FloatArray? = null, val dashOffset: Float = 0f,
        val opacity: Float = 1f,
        val ops: List<Op> = emptyList(),
        val clip: Path? = null,
        val anim: Anim? = null,
        val text: String? = null, val textX: Float = 0f, val textY: Float = 0f, val fontSize: Float = 16f,
        val serif: Boolean = false, val weight: Int = 400, val anchor: android.graphics.Paint.Align = android.graphics.Paint.Align.LEFT,
    ) {
        var fillBrush: Brush? = null
        var strokeBrush: Brush? = null
        var textPaint: android.graphics.Paint? = null
    }

    // ------------------------------------------------------------------ parsing

    private class El(val tag: String, val a: Map<String, String>, val kids: MutableList<El> = ArrayList(), var text: String = "")

    private fun readTree(xml: String): El {
        val p = Xml.newPullParser()
        p.setFeature(XmlPullParser.FEATURE_PROCESS_NAMESPACES, false)
        p.setInput(xml.reader())
        val stack = ArrayDeque<El>()
        var root: El? = null
        while (true) {
            when (p.next()) {
                XmlPullParser.START_TAG -> {
                    val attrs = HashMap<String, String>()
                    for (i in 0 until p.attributeCount) attrs[p.getAttributeName(i).substringAfter(':')] = p.getAttributeValue(i)
                    val e = El(p.name.substringAfter(':'), attrs)
                    stack.lastOrNull()?.kids?.add(e) ?: run { root = e }
                    stack.addLast(e)
                }
                XmlPullParser.TEXT -> stack.lastOrNull()?.let { it.text += p.text }
                XmlPullParser.END_TAG -> stack.removeLast()
                XmlPullParser.END_DOCUMENT -> break
            }
        }
        return root ?: error("empty svg")
    }

    fun load(context: Context, asset: String, fonts: Fonts, textMap: (String) -> String = { it }): Doc =
        parse(context.assets.open(asset).bufferedReader().use { it.readText() }, fonts, textMap)

    /** [textMap] rewrites <text> content, e.g. sample ₹ amounts into the user's currency. */
    fun parse(xml: String, fonts: Fonts, textMap: (String) -> String = { it }): Doc {
        val root = readTree(xml)
        val grads = HashMap<String, Gradient>()
        val clips = HashMap<String, El>()
        fun collect(e: El) {
            when (e.tag) {
                "linearGradient", "radialGradient" -> e.a["id"]?.let { id ->
                    val linear = e.tag == "linearGradient"
                    val v = if (linear) floatArrayOf(frac(e.a["x1"], 0f), frac(e.a["y1"], 0f), frac(e.a["x2"], 1f), frac(e.a["y2"], 0f))
                    else floatArrayOf(frac(e.a["cx"], .5f), frac(e.a["cy"], .5f), frac(e.a["r"], .5f))
                    val stops = e.kids.filter { it.tag == "stop" }.map { s ->
                        val st = styleMap(s.a["style"])
                        val c = color(s.a["stop-color"] ?: st["stop-color"]) ?: Color.Black
                        val op = (s.a["stop-opacity"] ?: st["stop-opacity"])?.toFloatOrNull() ?: 1f
                        frac(s.a["offset"], 0f) to c.copy(alpha = c.alpha * op)
                    }.toTypedArray()
                    grads[id] = Gradient(linear, v, stops)
                }
                "clipPath" -> e.a["id"]?.let { clips[it] = e }
            }
            e.kids.forEach(::collect)
        }
        collect(root)
        val vb = root.a["viewBox"]?.trim()?.split(Regex("[\\s,]+"))?.mapNotNull { it.toFloatOrNull() }
        val w = vb?.getOrNull(2) ?: root.a["width"]?.toFloatOrNull() ?: 390f
        val h = vb?.getOrNull(3) ?: root.a["height"]?.toFloatOrNull() ?: 420f

        fun shapePath(e: El): Path? {
            val a = e.a
            fun f(k: String, d: Float = 0f) = a[k]?.toFloatOrNull() ?: d
            return when (e.tag) {
                "rect" -> Path().apply {
                    val r = Rect(f("x"), f("y"), f("x") + f("width"), f("y") + f("height"))
                    val rx = a["rx"]?.toFloatOrNull() ?: a["ry"]?.toFloatOrNull() ?: 0f
                    val ry = a["ry"]?.toFloatOrNull() ?: rx
                    if (rx > 0 || ry > 0) addRoundRect(RoundRect(r, CornerRadius(rx, ry))) else addRect(r)
                }
                // Arc from 3 o'clock, clockwise — same start point and direction as SVG, so dashed donuts line up.
                "circle" -> Path().apply { addArc(Rect(Offset(f("cx"), f("cy")), f("r")), 0f, 360f) }
                "ellipse" -> Path().apply { addOval(Rect(f("cx") - f("rx"), f("cy") - f("ry"), f("cx") + f("rx"), f("cy") + f("ry"))) }
                "path" -> a["d"]?.let { PathParser().parsePathString(it).toPath() }
                else -> null
            }
        }

        class Inherit(val fill: String?, val stroke: String?, val strokeWidth: String?, val cap: String?, val join: String?,
                      val fillOpacity: String?, val strokeOpacity: String?, val family: String?, val size: String?, val weight: String?, val anchor: String?)

        fun build(e: El, inh: Inherit): Node? {
            if (e.tag in setOf("defs", "linearGradient", "radialGradient", "clipPath", "style", "title", "desc", "stop")) return null
            val st = styleMap(e.a["style"])
            fun at(k: String) = st[k] ?: e.a[k]
            val me = Inherit(
                at("fill") ?: inh.fill, at("stroke") ?: inh.stroke, at("stroke-width") ?: inh.strokeWidth,
                at("stroke-linecap") ?: inh.cap, at("stroke-linejoin") ?: inh.join,
                at("fill-opacity") ?: inh.fillOpacity, at("stroke-opacity") ?: inh.strokeOpacity,
                at("font-family") ?: inh.family, at("font-size") ?: inh.size, at("font-weight") ?: inh.weight, at("text-anchor") ?: inh.anchor,
            )
            val ops = parseTransform(e.a["transform"])
            val anim = parseAnim(e.a["class"], st)
            val clip = e.a["clip-path"]?.let { ref(it) }?.let { clips[it] }?.let { c ->
                Path().apply { c.kids.forEach { k -> shapePath(k)?.let { p -> addPath(p) } } }
            }
            val opacity = at("opacity")?.toFloatOrNull() ?: 1f
            fun paint(v: String?): Paint = when {
                v == null -> Paint.None
                v.startsWith("url(") -> ref(v)?.let { grads[it] }?.let { Paint.Grad(it) } ?: Paint.None
                else -> color(v)?.let { Paint.Solid(it) } ?: Paint.None
            }
            val fill = if (me.fill == null) Paint.Solid(Color.Black) else paint(me.fill)
            val stroke = paint(me.stroke)
            val cap = when (me.cap) { "round" -> StrokeCap.Round; "square" -> StrokeCap.Square; else -> StrokeCap.Butt }
            val join = when (me.join) { "round" -> StrokeJoin.Round; "bevel" -> StrokeJoin.Bevel; else -> StrokeJoin.Miter }
            val dash = at("stroke-dasharray")?.split(Regex("[\\s,]+"))?.mapNotNull { it.toFloatOrNull() }?.takeIf { it.isNotEmpty() }
                ?.let { if (it.size % 2 == 1) (it + it) else it }?.toFloatArray()
            val common = { children: List<Node>, path: Path?, bounds: Rect, text: Node? ->
                Node(
                    children = children, path = path, bounds = bounds, fill = fill, fillOpacity = me.fillOpacity?.toFloatOrNull() ?: 1f,
                    stroke = stroke, strokeOpacity = me.strokeOpacity?.toFloatOrNull() ?: 1f, strokeWidth = me.strokeWidth?.toFloatOrNull() ?: 1f,
                    cap = cap, join = join, dash = dash, dashOffset = at("stroke-dashoffset")?.toFloatOrNull() ?: 0f, opacity = opacity,
                    ops = ops, clip = clip, anim = anim,
                    text = text?.text, textX = text?.textX ?: 0f, textY = text?.textY ?: 0f, fontSize = text?.fontSize ?: 16f,
                    serif = text?.serif ?: false, weight = text?.weight ?: 400, anchor = text?.anchor ?: android.graphics.Paint.Align.LEFT,
                )
            }
            return when (e.tag) {
                "svg", "g" -> {
                    val kids = e.kids.mapNotNull { build(it, me) }
                    var b: Rect? = null
                    kids.forEach { k -> val kb = mapBounds(k.bounds, k.ops); b = b?.let { Rect(min(it.left, kb.left), min(it.top, kb.top), max(it.right, kb.right), max(it.bottom, kb.bottom)) } ?: kb }
                    common(kids, null, b ?: Rect.Zero, null)
                }
                "text" -> {
                    val size = me.size?.removeSuffix("px")?.toFloatOrNull() ?: 16f
                    val x = e.a["x"]?.toFloatOrNull() ?: 0f; val y = e.a["y"]?.toFloatOrNull() ?: 0f
                    val str = textMap(e.text.trim())
                    val anchorV = when (me.anchor) { "middle" -> android.graphics.Paint.Align.CENTER; "end" -> android.graphics.Paint.Align.RIGHT; else -> android.graphics.Paint.Align.LEFT }
                    val wApprox = str.length * size * 0.56f
                    val left = when (anchorV) { android.graphics.Paint.Align.CENTER -> x - wApprox / 2; android.graphics.Paint.Align.RIGHT -> x - wApprox; else -> x }
                    val proto = Node(text = str, textX = x, textY = y, fontSize = size, serif = me.family?.contains("Fraunces", true) == true || me.family?.contains("serif") == true && me.family.contains("sans") == false,
                        weight = me.weight?.toIntOrNull() ?: if (me.weight == "bold") 700 else 400, anchor = anchorV)
                    common(emptyList(), null, Rect(left, y - size, left + wApprox, y + size * 0.25f), proto)
                }
                else -> shapePath(e)?.let { p -> common(emptyList(), p, p.getBounds(), null) }
            }?.also { n ->
                if (n.text != null) n.textPaint = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply {
                    typeface = fonts.get(n.serif, n.weight); textSize = n.fontSize; textAlign = n.anchor
                }
                n.fillBrush = (n.fill as? Paint.Grad)?.let { brush(it.g, n.bounds) }
                n.strokeBrush = (n.stroke as? Paint.Grad)?.let { brush(it.g, n.bounds) }
            }
        }
        val node = build(root, Inherit(null, null, null, null, null, null, null, null, null, null, null)) ?: Node()
        return Doc(w, h, node)
    }

    private fun ref(v: String) = Regex("url\\(#([^)]+)\\)").find(v)?.groupValues?.get(1)
    private fun frac(v: String?, d: Float): Float = v?.trim()?.let { if (it.endsWith("%")) it.dropLast(1).toFloatOrNull()?.div(100f) else it.toFloatOrNull() } ?: d
    private fun styleMap(s: String?): Map<String, String> = s?.split(';')?.mapNotNull { kv ->
        val i = kv.indexOf(':'); if (i <= 0) null else kv.substring(0, i).trim() to kv.substring(i + 1).trim()
    }?.toMap() ?: emptyMap()

    internal fun color(v: String?): Color? {
        val s = v?.trim()?.lowercase() ?: return null
        return when {
            s == "none" || s == "transparent" -> null
            s == "white" -> Color.White
            s == "black" -> Color.Black
            s.startsWith("#") && s.length == 7 -> Color(0xFF000000 or s.substring(1).toLong(16))
            s.startsWith("#") && s.length == 4 -> Color(0xFF000000 or s.substring(1).map { "$it$it" }.joinToString("").toLong(16))
            else -> null
        }
    }

    private fun parseTransform(t: String?): List<Op> {
        if (t.isNullOrBlank()) return emptyList()
        return Regex("(\\w+)\\s*\\(([^)]*)\\)").findAll(t).mapNotNull { m ->
            val n = m.groupValues[2].trim().split(Regex("[\\s,]+")).mapNotNull { it.toFloatOrNull() }
            when (m.groupValues[1]) {
                "rotate" -> Op.Rotate(n.getOrElse(0) { 0f }, n.getOrElse(1) { 0f }, n.getOrElse(2) { 0f })
                "translate" -> Op.Translate(n.getOrElse(0) { 0f }, n.getOrElse(1) { 0f })
                "scale" -> Op.Scale(n.getOrElse(0) { 1f }, n.getOrElse(1) { n.getOrElse(0) { 1f } })
                else -> null
            }
        }.toList()
    }

    private val premium = CubicBezierEasing(.2f, .8f, .2f, 1f)
    private val easeInOut = CubicBezierEasing(.42f, 0f, .58f, 1f)
    private val easeOut = CubicBezierEasing(0f, 0f, .58f, 1f)
    private val ease = CubicBezierEasing(.25f, .1f, .25f, 1f)

    private fun easing(s: String?): Easing {
        s ?: return ease
        Regex("cubic-bezier\\(([^)]*)\\)").find(s)?.let { m ->
            val n = m.groupValues[1].split(',').map { it.trim().toFloat() }
            return CubicBezierEasing(n[0], n[1], n[2], n[3])
        }
        return when (s) { "linear" -> LinearEasing; "ease-in-out" -> easeInOut; "ease-out" -> easeOut; "ease-in" -> CubicBezierEasing(.42f, 0f, 1f, 1f); else -> ease }
    }

    private fun secs(s: String): Float? = when {
        s.endsWith("ms") -> s.dropLast(2).toFloatOrNull()?.div(1000f)
        s.endsWith("s") -> s.dropLast(1).toFloatOrNull()
        else -> null
    }

    private fun parseAnim(cls: String?, st: Map<String, String>): Anim? {
        val delay = st["animation-delay"]?.let { secs(it.trim()) } ?: 0f
        val bottom = st["transform-origin"]?.contains("bottom") == true
        st["animation"]?.let { a ->
            // "drift 7s linear infinite" / "pop .6s cubic-bezier(.3,1.4,.5,1) both"
            val name = a.trim().substringBefore(' ')
            val times = Regex("(?<![\\w.(,])(-?[\\d.]+m?s)\\b").findAll(a).map { it.value }.toList()
            val dur = times.getOrNull(0)?.let(::secs) ?: 1f
            val d2 = times.getOrNull(1)?.let(::secs)
            val ez = Regex("cubic-bezier\\([^)]*\\)|\\blinear\\b|ease-in-out|ease-out|ease-in|\\bease\\b").find(a)?.value
            return Anim(name, dur, d2 ?: delay, a.contains("infinite"), easing(ez), bottom)
        }
        val classes = cls?.split(' ')?.toSet() ?: return null
        return when {
            "fl" in classes -> Anim("fl", 5f, delay, true, easeInOut, false)
            "rise" in classes -> Anim("rise", .7f, delay, false, premium, false)
            else -> null
        }
    }

    private fun brush(g: Gradient, b: Rect): Brush? {
        if (b.width <= 0f || b.height <= 0f || g.stops.isEmpty()) return null
        return if (g.linear) Brush.linearGradient(
            *g.stops, start = Offset(b.left + g.v[0] * b.width, b.top + g.v[1] * b.height), end = Offset(b.left + g.v[2] * b.width, b.top + g.v[3] * b.height),
        ) else Brush.radialGradient(*g.stops, center = Offset(b.left + g.v[0] * b.width, b.top + g.v[1] * b.height), radius = g.v[2] * (b.width + b.height) / 2f)
    }

    private fun mapBounds(r: Rect, ops: List<Op>): Rect {
        if (ops.isEmpty()) return r
        val m = android.graphics.Matrix()
        ops.forEach { op ->
            when (op) {
                is Op.Rotate -> m.preRotate(op.deg, op.cx, op.cy)
                is Op.Translate -> m.preTranslate(op.x, op.y)
                is Op.Scale -> m.preScale(op.x, op.y)
            }
        }
        val rf = android.graphics.RectF(r.left, r.top, r.right, r.bottom); m.mapRect(rf)
        return Rect(rf.left, rf.top, rf.right, rf.bottom)
    }

    // ------------------------------------------------------------------ animation

    /** Keyframe track: offsets 0..1 → values, with the timing function applied per segment (as CSS does). */
    private fun track(p: Float, offs: FloatArray, vals: FloatArray, e: Easing): Float {
        if (p <= offs.first()) return vals.first()
        for (i in 1 until offs.size) if (p <= offs[i]) {
            val f = (p - offs[i - 1]) / (offs[i] - offs[i - 1])
            return vals[i - 1] + (vals[i] - vals[i - 1]) * e.transform(f.coerceIn(0f, 1f))
        }
        return vals.last()
    }

    internal fun state(a: Anim, t: Float): State? {
        val local = t - a.delay
        val p = if (a.infinite) {
            if (local < 0 && a.delay > 0) return null
            (((local % a.dur) + a.dur) % a.dur) / a.dur
        } else (local / a.dur).coerceIn(0f, 1f)
        val e = a.easing
        return when (a.name) {
            "fl" -> State(ty = track(p, floatArrayOf(0f, .5f, 1f), floatArrayOf(0f, -10f, 0f), e))
            "rise" -> State(ty = track(p, floatArrayOf(0f, 1f), floatArrayOf(18f, 0f), e), alpha = track(p, floatArrayOf(0f, 1f), floatArrayOf(0f, 1f), e))
            "drift" -> State(ty = track(p, floatArrayOf(0f, 1f), floatArrayOf(0f, -140f), e), alpha = track(p, floatArrayOf(0f, .2f, 1f), floatArrayOf(0f, .9f, 0f), e))
            "fall" -> State(ty = track(p, floatArrayOf(0f, .75f, 1f), floatArrayOf(-40f, 105f, 125f), e), alpha = track(p, floatArrayOf(0f, .2f, .75f, 1f), floatArrayOf(0f, 1f, 1f, 0f), e))
            "grow" -> State(sy = track(p, floatArrayOf(0f, 1f), floatArrayOf(0f, 1f), e))
            "pop" -> track(p, floatArrayOf(0f, 1f), floatArrayOf(0f, 1f), e).let { State(sx = it, sy = it) }
            "draw" -> State(dashOffset = track(p, floatArrayOf(0f, 1f), floatArrayOf(400f, 0f), e))
            else -> null
        }
    }

    // ------------------------------------------------------------------ drawing

    internal fun DrawScope.drawNode(n: Node, t: Float?, parentAlpha: Float) {
        val st = if (t != null) n.anim?.let { state(it, t) } else null
        val alpha = parentAlpha * (st?.alpha ?: n.opacity)
        if (alpha <= 0.002f) return
        val hasAnimTransform = st != null && (st.ty != 0f || st.sx != 1f || st.sy != 1f)
        if (st != null && (st.sx == 0f || st.sy == 0f)) return
        if (n.ops.isEmpty() && !hasAnimTransform && n.clip == null) { content(n, t, alpha, st); return }
        withTransform({
            n.ops.forEach { op ->
                when (op) {
                    is Op.Rotate -> rotate(op.deg, Offset(op.cx, op.cy))
                    is Op.Translate -> translate(op.x, op.y)
                    is Op.Scale -> scale(op.x, op.y, Offset.Zero)
                }
            }
            if (hasAnimTransform) {
                translate(0f, st!!.ty)
                if (st.sx != 1f || st.sy != 1f) {
                    val pivot = if (n.anim?.originBottom == true) Offset(n.bounds.center.x, n.bounds.bottom) else n.bounds.center
                    scale(st.sx, st.sy, pivot)
                }
            }
            n.clip?.let { clipPath(it) }
        }) { content(n, t, alpha, st) }
    }

    private fun DrawScope.content(n: Node, t: Float?, alpha: Float, st: State?) {
        if (n.children.isNotEmpty()) { n.children.forEach { drawNode(it, t, alpha) }; return }
        n.text?.let { txt ->
            val paint = n.textPaint ?: return
            val c = (n.fill as? Paint.Solid)?.color ?: Color.Black
            paint.color = c.copy(alpha = c.alpha * n.fillOpacity * alpha).toArgb()
            drawContext.canvas.nativeCanvas.drawText(txt, n.textX, n.textY, paint)
            return
        }
        val path = n.path ?: return
        when (val f = n.fill) {
            is Paint.Solid -> drawPath(path, f.color, alpha = (n.fillOpacity * alpha).coerceIn(0f, 1f))
            is Paint.Grad -> n.fillBrush?.let { drawPath(path, it, alpha = n.fillOpacity * alpha) }
            Paint.None -> {}
        }
        if (n.stroke != Paint.None && n.strokeWidth > 0f) {
            val offset = st?.dashOffset ?: n.dashOffset
            val effect = n.dash?.let { PathEffect.dashPathEffect(it, offset) }
            val style = Stroke(n.strokeWidth, cap = n.cap, join = n.join, pathEffect = effect)
            when (val s = n.stroke) {
                is Paint.Solid -> drawPath(path, s.color, alpha = n.strokeOpacity * alpha, style = style)
                is Paint.Grad -> n.strokeBrush?.let { drawPath(path, it, alpha = n.strokeOpacity * alpha, style = style) }
                Paint.None -> {}
            }
        }
    }
}

/**
 * Draws an [SvgArt.Doc] scaled to fit (xMidYMid meet). While [animate] is true its CSS animations run from t = 0;
 * otherwise the illustration shows its resting state (used for inactive slides and Reduce motion).
 * Decorative: hidden from screen readers.
 */
@Composable
fun SvgIllustration(doc: SvgArt.Doc, animate: Boolean, modifier: Modifier = Modifier) {
    val time by produceState<Float?>(null, animate) {
        value = null
        if (!animate) return@produceState
        val start = withFrameNanos { it }
        while (true) withFrameNanos { value = (it - start) / 1_000_000_000f }
    }
    Canvas(modifier.clearAndSetSemantics { }) {
        val s = min(size.width / doc.width, size.height / doc.height)
        val dx = (size.width - doc.width * s) / 2f
        val dy = (size.height - doc.height * s) / 2f
        withTransform({ translate(dx, dy); scale(s, s, Offset.Zero) }) {
            with(SvgArt) { drawNode(doc.root, time, 1f) }
        }
    }
}

/** Loads (once) an illustration from assets with the brand fonts. */
@Composable
fun rememberSvg(asset: String, fonts: SvgArt.Fonts): SvgArt.Doc? {
    val ctx = LocalContext.current
    val region = com.ghabga.app.model.Money.region
    val lang = com.ghabga.app.i18n.L10n.current.tag
    return remember(asset, region, lang) {
        // Labels ("Spent this month", "Food") in the app language; sample amounts in the user's currency.
        runCatching { SvgArt.load(ctx, asset, fonts) { t -> localiseSampleAmounts(com.ghabga.app.i18n.tr(t)) } }.onFailure { android.util.Log.w("SvgArt", "load $asset", it) }.getOrNull()
    }
}

private val sampleAmount = Regex("([+\u2212-]?)\u20B9([0-9][0-9,]*)")

/** Illustration sample amounts ("₹12,40,500", "−₹1,240") shown in the user's currency and number format. */
internal fun localiseSampleAmounts(s: String): String = sampleAmount.replace(s) { m ->
    val v = m.groupValues[2].replace(",", "").toLongOrNull() ?: return@replace m.value
    m.groupValues[1] + com.ghabga.app.model.Money.format(v * 100, decimals = false)
}
