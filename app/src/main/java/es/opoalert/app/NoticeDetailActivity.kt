package es.opoalert.app

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Intent
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Bundle
import android.view.Gravity
import android.view.View
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import org.json.JSONObject

/**
 * Detalle nativo de las convocatorias. Los colores y tarjetas son visuales;
 * las cifras mostradas proceden del encabezado oficial, nunca de suposiciones.
 */
class NoticeDetailActivity : Activity() {
    companion object {
        const val EXTRA_NOTICE = "es.opoalert.app.notice_json"
    }

    private lateinit var notice: Notice
    private lateinit var topFavorite: TextView
    private lateinit var favoriteAction: TextView
    /** Plazo leído de `docs/plazos` (null mientras carga o si no hay). */
    private var deadline: Deadline? = null
    private var inactiveDeadline = false
    private lateinit var tracking: LinearLayout
    private lateinit var followUpBox: LinearLayout

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val raw = intent.getStringExtra(EXTRA_NOTICE)
        notice = try {
            require(!raw.isNullOrBlank())
            Notice.fromJson(JSONObject(raw))
        } catch (_: Exception) {
            Toast.makeText(this, "No se pudo abrir la convocatoria.", Toast.LENGTH_LONG).show()
            finish()
            return
        }
        setContentView(createPage())
        SystemBars.fit(this)
        updateFavoriteState()
        ReviewPrompt.noticeOpened(this)
    }

    private fun createPage(): LinearLayout {
        val root = column().apply {
            setBackgroundColor(Color.parseColor("#F8FAFD"))
        }
        root.addView(topBar(), LinearLayout.LayoutParams(-1, dp(65)))
        val scroll = ScrollView(this).apply {
            isFillViewport = false
            clipToPadding = false
        }
        val content = column().apply {
            setPadding(dp(18), dp(8), dp(18), dp(25))
        }
        addBanner(content, top = 4)  // arriba, encima del título (lo separa del botón del PDF)
        addHero(content)
        addOfficialButton(content)
        addDeadline(content)
        tracking = column()
        content.addView(tracking, LinearLayout.LayoutParams(-1, -2))
        followUpBox = column()
        content.addView(followUpBox, LinearLayout.LayoutParams(-1, -2))
        addSede(content)
        addSummary(content)
        addBanner(content, top = 10)
        addOfficialSource(content)
        addActions(content)
        addBanner(content, top = 22)
        scroll.addView(content)
        root.addView(scroll, LinearLayout.LayoutParams(-1, 0, 1f))
        return root
    }

    private fun topBar(): LinearLayout {
        val bar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(16), dp(6), dp(16), dp(4))
        }
        val back = text("‹", 38f, "#13294B").apply {
            gravity = Gravity.CENTER
            background = rounded("#FFFFFF", 25, "#E4EAF2")
            contentDescription = "Volver al listado"
            isClickable = true
            isFocusable = true
            setOnClickListener { finish() }
        }
        bar.addView(back, LinearLayout.LayoutParams(dp(47), dp(47)))
        val brand = column().apply {
            gravity = Gravity.CENTER
        }
        brand.addView(text("OpoAlert", 21f, "#0E366C", true).apply {
            gravity = Gravity.CENTER
        })
        brand.addView(text("Empleo público a tu alcance", 10f, "#8390A4").apply {
            gravity = Gravity.CENTER
        })
        bar.addView(brand, LinearLayout.LayoutParams(0, -2, 1f))
        topFavorite = text("☆", 30f, "#147BD1").apply {
            gravity = Gravity.CENTER
            background = rounded("#FFFFFF", 24, "#E4EAF2")
            contentDescription = "Guardar o quitar de favoritas"
            isClickable = true
            isFocusable = true
            setOnClickListener { changeFavorite() }
        }
        bar.addView(topFavorite, LinearLayout.LayoutParams(dp(47), dp(47)))
        return bar
    }

    private fun addHero(content: LinearLayout) {
        val badgeRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(0, dp(8), 0, dp(6))
        }
        val procedure = NoticeText.isProcedureUpdate(notice.title)
        val pool = notice.type.startsWith("Bolsa", true)
        val badgeLabel = when {
            procedure -> "TRÁMITE DEL PROCESO"
            pool -> "BOLSA DE TRABAJO"
            else -> "PLAZA / OPOSICIÓN"
        }
        val badgeColor = when {
            procedure -> "#B45309"
            pool -> "#0F766E"
            else -> "#1D4ED8"
        }
        val badgeBackground = when {
            procedure -> "#FEF3C7"
            pool -> "#DEF7EF"
            else -> "#E6EFFF"
        }
        badgeRow.addView(text(badgeLabel, 11f, badgeColor, true).apply {
            setPadding(dp(11), dp(7), dp(11), dp(7))
            background = rounded(badgeBackground, 10)
        })
        // Solo lo que dice el título: si no da una cifra clara, no se muestra.
        val places = NoticeDetails.placesInTitle(notice.title)
        if (places != null) {
            badgeRow.addView(text(if (places == 1) "1 plaza" else "$places plazas", 11f, "#B4530A", true).apply {
                setPadding(dp(9), dp(7), dp(9), dp(7))
                background = rounded("#FFF0E5", 10)
            }, LinearLayout.LayoutParams(-2, -2).apply { marginStart = dp(8) })
        }
        val group = NoticeDetails.groupInTitle(notice.title)
        if (group != null) {
            badgeRow.addView(text("Grupo " + group, 11f, "#28517E", true).apply {
                setPadding(dp(9), dp(7), dp(9), dp(7))
                background = rounded("#EDF3FB", 10)
            }, LinearLayout.LayoutParams(-2, -2).apply { marginStart = dp(8) })
        }
        content.addView(badgeRow)

        content.addView(text(NoticeText.headline(notice.title), 23f, "#0E1C36", true).apply {
            setLineSpacing(dp(3).toFloat(), 1.03f)
            setPadding(0, dp(3), 0, dp(8))
        })
        content.addView(text(notice.entity, 14f, "#5C6B80", true).apply {
            setLineSpacing(dp(2).toFloat(), 1f)
        })
        content.addView(text("⌖  " + notice.province + "     •     " + notice.date, 12f, "#697C95").apply {
            setPadding(0, dp(8), 0, dp(16))
        })
    }

    private fun addSummary(content: LinearLayout) {
        content.addView(text("Resumen del anuncio", 18f, "#11213D", true).apply {
            setPadding(0, dp(21), 0, dp(9))
        })
        // Reproducimos el texto oficial: no inventamos requisitos, plazos ni modalidades.
        val card = column().apply {
            background = rounded("#FFFFFF", 16, "#E9EEF6")
            setPadding(dp(15), dp(15), dp(15), dp(15))
        }
        card.addView(text(notice.title.trim(), 14f, "#35435C").apply {
            setLineSpacing(dp(4).toFloat(), 1.06f)
        })
        content.addView(card)
    }

    private fun addOfficialSource(content: LinearLayout) {
        content.addView(text("Datos de la publicación", 18f, "#11213D", true).apply {
            setPadding(0, dp(20), 0, dp(9))
        })
        val card = column().apply {
            background = rounded("#EEF3FA", 16)
            setPadding(dp(14), dp(12), dp(14), dp(13))
        }
        val province = when (notice.province) {
            "Valencia" -> "Boletín Oficial de la Provincia de Valencia"
            "Alicante" -> "Boletín Oficial de la Provincia de Alicante"
            "Castellón" -> "Boletín Oficial de la Provincia de Castellón"
            "España (BOE)" -> "Boletín Oficial del Estado (BOE)"
            "Madrid" -> "Boletín Oficial de la Comunidad de Madrid (BOCM)"
            "Castilla-La Mancha (DOCM)" -> "Diario Oficial de Castilla-La Mancha (DOCM)"
            "Albacete" -> "Boletín Oficial de la Provincia de Albacete"
            "Ciudad Real" -> "Boletín Oficial de la Provincia de Ciudad Real"
            "Cuenca" -> "Boletín Oficial de la Provincia de Cuenca"
            "Guadalajara" -> "Boletín Oficial de la Provincia de Guadalajara"
            "Toledo" -> "Boletín Oficial de la Provincia de Toledo"
            "Huelva" -> "Boletín Oficial de la Provincia de Huelva"
            "Tarragona (BOP)" -> "Boletín Oficial de la Provincia de Tarragona"
            "Barcelona (BOP)" -> "Boletín Oficial de la Provincia de Barcelona"
            "Girona (BOP)" -> "Boletín Oficial de la Provincia de Girona"
            "Huesca" -> "Boletín Oficial de la Provincia de Huesca"
            "Teruel" -> "Boletín Oficial de la Provincia de Teruel"
            "Zaragoza" -> "Boletín Oficial de la Provincia de Zaragoza"
            "Almería" -> "Boletín Oficial de la Provincia de Almería"
            "Cádiz" -> "Boletín Oficial de la Provincia de Cádiz"
            "Badajoz" -> "Boletín Oficial de la Provincia de Badajoz"
            "Cáceres" -> "Boletín Oficial de la Provincia de Cáceres"
            "Extremadura (DOE)" -> "Diario Oficial de Extremadura (DOE)"
            "Región de Murcia (BORM)" -> "Boletín Oficial de la Región de Murcia (BORM)"
            "Álava" -> "Boletín Oficial del Territorio Histórico de Álava (BOTHA)"
            "Bizkaia" -> "Boletín Oficial de Bizkaia (BOB)"
            "Gipuzkoa" -> "Boletín Oficial de Gipuzkoa (BOG)"
            "País Vasco (BOPV)" -> "Boletín Oficial del País Vasco (BOPV)"
            "A Coruña" -> "Boletín Oficial de la Provincia de A Coruña"
            "Lugo" -> "Boletín Oficial de la Provincia de Lugo"
            "Ourense" -> "Boletín Oficial de la Provincia de Ourense"
            "Pontevedra" -> "Boletín Oficial de la Provincia de Pontevedra"
            "Galicia (DOG)" -> "Diario Oficial de Galicia (DOG)"
            "Aragón (BOA)" -> "Boletín Oficial de Aragón (BOA)"
            "Andalucía (BOJA)" -> "Boletín Oficial de la Junta de Andalucía (BOJA)"
            "Comunidad Valenciana (DOGV)" -> "Diari Oficial de la Generalitat Valenciana (DOGV)"
            "Illes Balears (BOIB)" -> "Boletín Oficial de las Illes Balears (BOIB)"
            "Canarias (BOC)" -> "Boletín Oficial de Canarias (BOC)"
            "Las Palmas (BOP)" -> "Boletín Oficial de la Provincia de Las Palmas"
            "Santa Cruz de Tenerife (BOP)" -> "Boletín Oficial de la Provincia de Santa Cruz de Tenerife"
            "Melilla (BOME)" -> "Boletín Oficial de la Ciudad Autónoma de Melilla (BOME)"
            "Barcelona", "Girona", "Lleida", "Tarragona" -> "CIDO · Diputació de Barcelona (procesos selectivos)"
            else -> "Boletín Oficial Provincial"
        }
        card.addView(text("▤  " + province, 13f, "#203856", true))
        val reference = if (notice.id.startsWith("CIDO"))
            "Actualización " + notice.date + "   ·   Ref. " + notice.id
        else if (notice.id.startsWith("BA-"))
            "BOP Barcelona · " + notice.date + "   ·   Registro " + notice.id
        else (when (notice.province) { Province.BOE.label -> "BOE n.º "; Province.MADRID.label -> "BOCM n.º "; Province.CLM_DOCM.label -> "DOCM n.º "; Province.CYL_BOCYL.label -> "BOCYL n.º "; Province.EXTREMADURA_DOE.label -> "DOE n.º "; Province.MURCIA_BORM.label -> "BORM n.º "; Province.PAIS_VASCO_BOPV.label -> "BOPV n.º "; Province.ALAVA_BOTHA.label -> "BOTHA n.º "; Province.BIZKAIA_BOB.label -> "BOB n.º "; Province.GIPUZKOA_BOG.label -> "BOG n.º "; Province.GALICIA_DOG.label -> "DOG n.º "; Province.ARAGON_BOA.label -> "BOA n.º "; Province.ANDALUCIA_BOJA.label -> "BOJA n.º "; Province.VALENCIA_DOGV.label -> "DOGV n.º "; Province.BALEARES_BOIB.label -> "BOIB n.º "; Province.CANARIAS_BOC.label -> "BOC n.º "; Province.MELILLA_BOME.label -> "BOME n.º "; Province.RIOJA_BOR.label -> "BOR n.º "; else -> "BOP n.º " }) +
            notice.bulletin + "   ·   Registro " + notice.id
        card.addView(text(reference, 11f, "#60748C").apply {
            setPadding(dp(2), dp(8), 0, 0)
        })
        content.addView(card)
    }

    /** El documento oficial es lo que se viene a buscar: justo debajo del título. */
    private fun addOfficialButton(content: LinearLayout) {
        content.addView(action(if (officialIsPdf()) "▤   Ver PDF oficial" else when {
            notice.id.startsWith("CIDO") -> "▤   Ver convocatoria en CIDO"
            else -> "▤   Ver anuncio oficial"
        }, "#FE4559", "#FFFFFF") { openOfficial() },
            LinearLayout.LayoutParams(-1, dp(54)).apply { topMargin = dp(16); bottomMargin = dp(14) })
    }

    /**
     * Plazo de presentación copiado del anuncio (lo lee `backend/plazos.py`). Solo los días
     * y la frase literal: no se calcula ninguna fecha, porque el plazo suele empezar con
     * otra publicación (el extracto en el BOE) y los festivos cambian en cada municipio.
     */
    private fun addDeadline(content: LinearLayout) {
        if (!officialIsPdf() || NoticeText.isProcedureUpdate(notice.title)) return
        val province = Province.fromLabel(notice.province) ?: Province.fromNoticeId(notice.id)
        val card = column().apply {
            visibility = View.GONE
            background = rounded("#FFF7E8", 16, "#F5D9A8")
            setPadding(dp(16), dp(14), dp(16), dp(14))
        }
        content.addView(card, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(6) })
        Thread {
            val status = DeadlineStore.inactive(applicationContext, province)[notice.url]
            val deadline = if (status == null) DeadlineStore.find(applicationContext, province, notice.url) else null
            runOnUiThread {
                if (isFinishing || isDestroyed) return@runOnUiThread
                if (status != null) {
                    inactiveDeadline = true
                    FavoriteAgenda.clearInactiveDeadline(applicationContext, notice)
                    card.addView(text(status.label, 18f, "#B45309", true))
                    status.announcement?.let { link ->
                        card.addView(action("Ver anuncio del cambio", "#FE4559", "#FFFFFF") { openSede(link) },
                            LinearLayout.LayoutParams(-1, dp(52)))
                    }
                    card.visibility = View.VISIBLE
                    renderTracking()
                    return@runOnUiThread
                }
                if (deadline == null) return@runOnUiThread
                this.deadline = deadline
                rememberDeadline()
                card.addView(text("⏱  PLAZO DE PRESENTACIÓN", 11f, "#B45309", true))
                card.addView(text(deadline.label, 22f, "#13223C", true).apply { setPadding(0, dp(7), 0, dp(8)) })
                card.addView(text("Según el anuncio:", 11.5f, "#7A5A2B", true))
                card.addView(text("«" + deadline.text + "»", 13f, "#4A3B22").apply {
                    setTypeface(typeface, Typeface.ITALIC)
                    setLineSpacing(dp(2).toFloat(), 1f)
                    setPadding(0, dp(4), 0, dp(10))
                })
                card.addView(text("▤  Ver en el PDF (pág. " + deadline.page + ")", 14f, "#C2410C", true).apply {
                    isClickable = true
                    isFocusable = true
                    setPadding(0, dp(4), 0, dp(8))
                    setOnClickListener { openOfficial(deadline.page) }
                })
                val until = deadline.until
                if (until != null) {
                    card.addView(text("Acaba como pronto el " + FavoriteAgenda.longDay(until) +
                        if (until.isBefore(java.time.LocalDate.now())) " (ya ha pasado)" else "",
                        14f, "#13223C", true).apply { setPadding(0, 0, 0, dp(6)) })
                    card.addView(text(
                        "Fecha orientativa: cuenta desde la publicación en este boletín, sin sábados, domingos ni " +
                            "fiestas nacionales. Los festivos de tu comunidad o municipio pueden alargarlo unos días. " +
                            "Compruébalo siempre en el anuncio oficial.",
                        10.5f, "#8A6D3B"
                    ))
                } else {
                    card.addView(text(
                        "OpoAlert no calcula la fecha: el plazo puede empezar con otra publicación (por ejemplo, " +
                            "el extracto en el BOE). Compruébalo siempre en el anuncio oficial.",
                        10.5f, "#8A6D3B"
                    ))
                }
                card.visibility = View.VISIBLE
                renderTracking()
            }
        }.start()
    }

    /**
     * Sede electrónica de quien convoca, si el anuncio la escribe (la copia
     * `backend/plazos.py`). Se abre en el navegador del móvil.
     */
    private fun addSede(content: LinearLayout) {
        if (!officialIsPdf()) return
        val province = Province.fromLabel(notice.province) ?: Province.fromNoticeId(notice.id)
        val holder = column().apply { visibility = View.GONE }
        content.addView(holder, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(8); bottomMargin = dp(6) })
        Thread {
            val sede = DeadlineStore.findSede(applicationContext, province, notice.url)
            runOnUiThread {
                if (sede == null || isFinishing || isDestroyed) return@runOnUiThread
                holder.addView(action("🏛   Ir a la sede electrónica", "#E8F5EE", "#13795B") { openSede(sede) },
                    LinearLayout.LayoutParams(-1, dp(52)))
                holder.addView(text(
                    sede.removePrefix("https://").removeSuffix("/") + " · dirección copiada del anuncio",
                    10.5f, "#5E7A6C"
                ).apply {
                    gravity = Gravity.CENTER
                    setPadding(dp(4), dp(6), dp(4), 0)
                })
                holder.visibility = View.VISIBLE
            }
        }.start()
    }

    private fun openSede(address: String) {
        val link = Uri.parse(address)
        if (link.scheme != "https") return
        try {
            startActivity(Intent(Intent.ACTION_VIEW, link).addCategory(Intent.CATEGORY_BROWSABLE))
        } catch (_: ActivityNotFoundException) {
            Toast.makeText(this, "No hay navegador para abrir la sede.", Toast.LENGTH_LONG).show()
        }
    }

    /** Enlaces que son páginas web (fichas) y no PDF: se abren en el navegador. */
    private fun officialIsPdf(item: Notice = notice): Boolean = !(
        item.id.startsWith("CIDO") ||
            item.province == "Teruel" ||
            (item.province == Province.RIOJA_BOR.label && item.url.contains("ExportarBoletinServlet")) ||
            item.url.contains("dogc.gencat.cat/") ||
            item.url.contains("bon.navarra.es/")
        )

    private fun addActions(content: LinearLayout) {
        content.addView(action("↗   Compartir convocatoria", "#E2F1FF", "#0877C9") { share() },
            LinearLayout.LayoutParams(-1, dp(52)).apply { topMargin = dp(19) })
        favoriteAction = action("☆   Guardar en favoritas", "#FFF0E3", "#C96812") {
            changeFavorite()
        }
        content.addView(favoriteAction, LinearLayout.LayoutParams(-1, dp(52)).apply {
            topMargin = dp(9)
        })
        content.addView(text(
            "OpoAlert no es una aplicación oficial. Las bases, requisitos y plazos válidos son los publicados por la Administración competente.",
            10.5f, "#8190A5"
        ).apply { setPadding(dp(4), dp(14), dp(4), 0) })
    }

    private val banners = mutableListOf<com.google.android.gms.ads.AdView>()

    /**
     * Banners de la ficha: arriba (encima del título), a mitad (entre el resumen y los datos) y al final, lejos de los
     * botones. Solo aparecen cuando han cargado.
     */
    private fun addBanner(content: LinearLayout, top: Int) {
        val block = column().apply {
            visibility = View.GONE
            gravity = Gravity.CENTER_HORIZONTAL
            setPadding(0, dp(top), 0, dp(if (top < 20) 10 else 0))
        }
        content.addView(block, LinearLayout.LayoutParams(-1, -2))
        DemoAds.detailBanner(this) { ad ->
            if (block.childCount == 0) {
                block.addView(text("PUBLICIDAD", 10f, "#64748B").apply {
                    gravity = Gravity.CENTER
                    setPadding(0, 0, 0, dp(8))
                })
                (ad.parent as? android.view.ViewGroup)?.removeView(ad)
                block.addView(ad, LinearLayout.LayoutParams(-2, -2))
            }
            block.visibility = View.VISIBLE
        }?.let { banners.add(it) }
    }

    override fun onPause() {
        banners.forEach { it.pause() }
        super.onPause()
    }

    override fun onResume() {
        super.onResume()
        banners.forEach { it.resume() }
    }

    override fun onDestroy() {
        banners.forEach { it.destroy() }
        banners.clear()
        super.onDestroy()
    }

    private fun updateFavoriteState() {
        val saved = FavoritesStore.contains(this, notice.id)
        topFavorite.text = if (saved) "★" else "☆"
        favoriteAction.text = if (saved) "★   Quitar de favoritas" else "☆   Guardar en favoritas"
        renderTracking()
        renderFollowUps()
    }

    /**
     * Seguimiento de la favorita (1.59.0, Premium): otros anuncios que pueden ser de la misma
     * convocatoria, en orden de fecha. Cada uno pregunta «¿Es de esta convocatoria?»; «No» lo
     * oculta para siempre. Nunca se afirma: se encuentran por el organismo y el puesto.
     */
    private fun renderFollowUps() {
        if (!::followUpBox.isInitialized) return
        followUpBox.removeAllViews()
        if (!FavoritesStore.contains(this, notice.id) || !Premium.alertsUnlocked(this)) return
        val state = FollowUps.state(this, notice.id)
        val card = column().apply {
            background = rounded("#FFFFFF", 16, "#DDD3FB")
            setPadding(dp(16), dp(14), dp(16), dp(12))
        }
        card.addView(text("SEGUIMIENTO", 11f, "#7C3AED", true))
        val local = FollowUpMatcher.localOrg(notice.entity, notice.title) != null
        val steps = state.visible.sortedBy { FollowUps.dayKey(it.notice.date) }
        val province = Province.fromLabel(notice.province) ?: Province.fromNoticeId(notice.id)
        addTimelineRow(card, FollowUpMatcher.stepOf(notice.title, province == Province.BOE) + " · la que guardaste",
            notice, null, unread = false)
        for (item in steps) addTimelineRow(card, item.step, item.notice, item, item.unread)
        val note = when {
            !local -> "El seguimiento solo funciona con convocatorias de ayuntamientos, diputaciones, comarcas, " +
                "mancomunidades y cabildos: en las de otros organismos los títulos no permiten distinguir cada proceso."
            !state.initialized -> "Buscando otros anuncios de esta convocatoria…"
            steps.isEmpty() -> "Aún no hay otros anuncios de esta convocatoria. Si aparece uno posible, te avisaremos."
            else -> null
        }
        note?.let { card.addView(text(it, 13f, "#3B2A63").apply { setPadding(0, dp(8), 0, dp(4)) }) }
        card.addView(text("Encontrado por el organismo y el puesto. Comprueba siempre el anuncio oficial.",
            11.5f, "#64748B").apply { setPadding(0, dp(10), 0, 0) })
        followUpBox.addView(card, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(6); bottomMargin = dp(6) })
        FollowUps.markRead(this, notice.id)
    }

    private fun addTimelineRow(card: LinearLayout, step: String, item: Notice, followUp: FollowUpItem?, unread: Boolean) {
        val row = column().apply { setPadding(0, dp(10), 0, dp(4)) }
        val head = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        head.addView(text("●", 10f, if (followUp == null) "#94A3B8" else "#7C3AED"))
        head.addView(text(step, 13.5f, "#17243C", true).apply { setPadding(dp(8), 0, 0, 0) },
            LinearLayout.LayoutParams(0, -2, 1f))
        if (unread) head.addView(text("NOVEDAD", 9f, "#FFFFFF", true).apply {
            setPadding(dp(7), dp(4), dp(7), dp(4))
            background = rounded("#7C3AED", 8)
        })
        row.addView(head)
        row.addView(text(item.date + " · " + item.province, 12f, "#64748B").apply { setPadding(dp(18), dp(3), 0, 0) })
        row.addView(text(NoticeText.headline(item.title), 12.5f, "#3B4A63").apply {
            maxLines = 3
            ellipsize = android.text.TextUtils.TruncateAt.END
            setPadding(dp(18), dp(3), 0, 0)
        })
        if (followUp != null) {
            val buttons = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER_VERTICAL
                setPadding(dp(18), dp(6), 0, dp(4))
            }
            if (followUp.state == FollowUpItem.YES) {
                buttons.addView(text("✓ Es de esta convocatoria", 12.5f, "#13795B", true), LinearLayout.LayoutParams(0, -2, 1f))
            } else {
                buttons.addView(text("¿Es de esta convocatoria?", 12.5f, "#3B2A63"), LinearLayout.LayoutParams(0, -2, 1f))
                buttons.addView(smallButton("Sí", "#EDE9FE", "#6D28D9") {
                    FollowUps.answer(this, notice.id, item.id, yes = true)
                    renderFollowUps()
                })
                buttons.addView(smallButton("No", "#F1F5F9", "#475569") {
                    FollowUps.answer(this, notice.id, item.id, yes = false)
                    Toast.makeText(this, "No volverá a aparecer en el seguimiento", Toast.LENGTH_SHORT).show()
                    renderFollowUps()
                })
            }
            buttons.addView(smallButton(if (officialIsPdf(item)) "Ver PDF" else "Ver anuncio", "#E4EDFF", "#1E4FD5") {
                openNotice(item)
            })
            row.addView(buttons)
        }
        card.addView(row)
    }

    private fun smallButton(label: String, fill: String, color: String, click: () -> Unit): TextView =
        text(label, 12.5f, color, true).apply {
            gravity = Gravity.CENTER
            minHeight = dp(34)
            minWidth = dp(44)
            setPadding(dp(10), 0, dp(10), 0)
            background = rounded(fill, 10)
            isClickable = true
            isFocusable = true
            setOnClickListener { click() }
            layoutParams = LinearLayout.LayoutParams(-2, -2).apply { marginStart = dp(6) }
        }

    /** Abre el anuncio oficial de un paso del seguimiento (mismas comprobaciones que el de la ficha). */
    private fun openNotice(item: Notice) {
        val province = Province.fromLabel(item.province) ?: Province.fromNoticeId(item.id)
        val link = Uri.parse(item.url)
        if (link.scheme != "https" || link.host != province.pdfHost || !province.allowsOfficialPath(link.path.orEmpty())) {
            Toast.makeText(this, "El enlace oficial no se ha podido verificar.", Toast.LENGTH_LONG).show()
            return
        }
        if (officialIsPdf(item)) {
            PdfViewerActivity.open(this, item.url, NoticeText.headline(item.title))
            return
        }
        try {
            startActivity(Intent(Intent.ACTION_VIEW, link))
        } catch (_: ActivityNotFoundException) {
            Toast.makeText(this, "No hay aplicación para abrir la publicación.", Toast.LENGTH_LONG).show()
        }
    }

    /** Guarda la fecha orientativa en la agenda de la favorita (para ordenar Favoritas). */
    private fun rememberDeadline() {
        if (!FavoritesStore.contains(this, notice.id)) return
        if (inactiveDeadline) {
            FavoriteAgenda.clearInactiveDeadline(applicationContext, notice)
            return
        }
        val until = deadline?.until
        FavoriteAgenda.update(this, notice.id) { it.copy(until = until ?: it.until, checked = true) }
        DeadlineReminder.sync(this, notice)
        // Sin permiso de notificaciones (Android 13+) el recordatorio no llegaría.
        if (DeadlineReminder.plannedDay(this, notice) != null && android.os.Build.VERSION.SDK_INT >= 33 &&
            checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) !=
            android.content.pm.PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(android.Manifest.permission.POST_NOTIFICATIONS), 57)
        }
    }

    /**
     * «Mi seguimiento» de una favorita: recordatorio del plazo, «ya la he presentado» y una nota.
     * Es de Premium (como las alertas); sin Premium se explica y abre la pantalla de Premium.
     */
    private fun renderTracking() {
        if (!::tracking.isInitialized) return
        tracking.removeAllViews()
        if (!FavoritesStore.contains(this, notice.id)) return
        val entry = FavoriteAgenda.get(this, notice.id)
        val unlocked = Premium.alertsUnlocked(this)
        val card = column().apply {
            background = rounded("#F3F0FF", 16, "#DDD3FB")
            setPadding(dp(16), dp(14), dp(16), dp(12))
        }
        card.addView(text("★  MI SEGUIMIENTO", 11f, "#6D28D9", true))
        if (!unlocked) {
            card.addView(text(
                "Con OpoAlert Premium te avisamos antes de que acabe el plazo y si sale otro anuncio de " +
                    "esta convocatoria, marcas las solicitudes que ya has presentado y guardas tus notas.", 13f, "#3B2A63"
            ).apply { setPadding(0, dp(8), 0, dp(10)) })
            card.addView(action("Ver Premium (prueba gratis)", "#6D28D9", "#FFFFFF") {
                PremiumDialog.show(this) { renderTracking() }
            }, LinearLayout.LayoutParams(-1, dp(46)))
            tracking.addView(card, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(8); bottomMargin = dp(6) })
            return
        }
        val planned = DeadlineReminder.plannedDay(this, notice)
        val reminder = when {
            entry.submitted -> "Solicitud presentada: no hace falta recordatorio."
            planned != null -> "🔔 Te avisaremos el " + FavoriteAgenda.longDay(planned) + " a las 9:00."
            deadline?.until != null -> "El plazo orientativo ya ha pasado."
            else -> "Sin recordatorio: este anuncio no permite estimar la fecha de fin."
        }
        card.addView(text(reminder, 13f, "#3B2A63").apply { setPadding(0, dp(8), 0, dp(8)) })
        card.addView(text(if (entry.submitted) "☑  Ya he presentado la solicitud" else "☐  Ya he presentado la solicitud",
            14f, "#3B2A63", true).apply {
            minHeight = dp(40)
            gravity = Gravity.CENTER_VERTICAL
            isClickable = true
            isFocusable = true
            setOnClickListener {
                FavoriteAgenda.update(this@NoticeDetailActivity, notice.id) { it.copy(submitted = !it.submitted) }
                DeadlineReminder.sync(this@NoticeDetailActivity, notice)
                renderTracking()
            }
        })
        card.addView(text(if (entry.note.isBlank()) "✎  Añadir una nota" else "✎  " + entry.note, 13.5f,
            if (entry.note.isBlank()) "#6D28D9" else "#3B2A63", entry.note.isBlank()).apply {
            minHeight = dp(40)
            gravity = Gravity.CENTER_VERTICAL
            isClickable = true
            isFocusable = true
            setOnClickListener { editNote(entry.note) }
        })
        tracking.addView(card, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(8); bottomMargin = dp(6) })
    }

    private fun editNote(current: String) {
        val input = android.widget.EditText(this).apply {
            setText(current)
            hint = "Por ejemplo: pagar la tasa antes del viernes"
            filters = arrayOf(android.text.InputFilter.LengthFilter(FavoriteAgenda.NOTE_MAX))
            minLines = 2
        }
        val box = android.widget.FrameLayout(this).apply {
            setPadding(dp(20), dp(8), dp(20), 0)
            addView(input)
        }
        android.app.AlertDialog.Builder(this)
            .setTitle("Nota de esta convocatoria")
            .setView(box)
            .setPositiveButton("Guardar") { _, _ ->
                FavoriteAgenda.update(this, notice.id) { it.copy(note = input.text.toString().trim()) }
                renderTracking()
            }
            .setNegativeButton("Cancelar", null)
            .show()
    }

    private fun changeFavorite() {
        try {
            val saved = FavoritesStore.toggle(this, notice)
            if (saved) {
                rememberDeadline()
                searchFollowUps()
            } else {
                FavoriteAgenda.remove(this, notice.id)
                DeadlineReminder.cancel(this, notice.id)
                FollowUps.remove(this, notice.id)
            }
            updateFavoriteState()
            Toast.makeText(this,
                if (saved) "Guardada en favoritas" else "Eliminada de favoritas",
                Toast.LENGTH_SHORT).show()
            if (saved) PremiumNudge.afterSaving(this) {}
        } catch (_: Exception) {
            Toast.makeText(this, "No se pudo guardar el cambio", Toast.LENGTH_LONG).show()
        }
    }

    /** Al guardarla, busca ya sus posibles pasos (en segundo plano, solo Premium). */
    private fun searchFollowUps() {
        if (!Premium.alertsUnlocked(this)) return
        val context = applicationContext
        Thread {
            try { FollowUps.check(context, emptyMap()) } catch (_: Exception) { }
            runOnUiThread { if (!isFinishing) renderFollowUps() }
        }.start()
    }

    private fun share() {
        val message = ShareText.message(notice, deadline)
        try {
            startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).apply {
                type = "text/plain"
                putExtra(Intent.EXTRA_SUBJECT, ShareText.SUBJECT)
                putExtra(Intent.EXTRA_TEXT, message)
            }, "Compartir convocatoria"))
        } catch (_: ActivityNotFoundException) {
            Toast.makeText(this, "No hay aplicaciones para compartir", Toast.LENGTH_LONG).show()
        }
    }

    private fun openOfficial(page: Int? = null) {
        val province = Province.fromLabel(notice.province) ?: Province.fromNoticeId(notice.id)
        val link = Uri.parse(notice.url)
        if (link.scheme != "https" ||
            link.host != province.pdfHost ||
            !province.allowsOfficialPath(link.path.orEmpty())) {
            Toast.makeText(this, "El enlace oficial no se ha podido verificar.", Toast.LENGTH_LONG).show()
            return
        }
        // El PDF se ve dentro de la app; si no fuera un PDF, el visor lo abre fuera.
        if (officialIsPdf()) {
            val address = if (page != null && !notice.url.contains('#')) notice.url + "#page=" + page else notice.url
            PdfViewerActivity.open(this, address, NoticeText.headline(notice.title))
            return
        }
        try {
            startActivity(Intent(Intent.ACTION_VIEW, link))
        } catch (_: ActivityNotFoundException) {
            Toast.makeText(this, "No hay aplicación para abrir la publicación.", Toast.LENGTH_LONG).show()
        }
    }

    private fun action(label: String, background: String, foreground: String, click: () -> Unit): TextView =
        text(label, 15f, foreground, true).apply {
            gravity = Gravity.CENTER
            this.background = rounded(background, 16)
            isClickable = true
            isFocusable = true
            minHeight = dp(48)
            setOnClickListener { click() }
        }

    private fun column(): LinearLayout = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
    }

    private fun text(s: String, size: Float, color: String, bold: Boolean = false): TextView =
        TextView(this).apply {
            text = s
            textSize = size
            includeFontPadding = false
            setTextColor(Color.parseColor(color))
            if (bold) typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
        }

    private fun rounded(fill: String, corner: Int, stroke: String? = null): GradientDrawable =
        GradientDrawable().apply {
            shape = GradientDrawable.RECTANGLE
            cornerRadius = dp(corner).toFloat()
            setColor(Color.parseColor(fill))
            if (stroke != null) setStroke(dp(1), Color.parseColor(stroke))
        }

    private fun dp(value: Int): Int = (value * resources.displayMetrics.density + 0.5f).toInt()
}
