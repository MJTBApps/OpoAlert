import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

// Datos privados de la versión de Google Play: clave de subida e identificadores
// reales de AdMob. Nunca en el repositorio (es público): están en el iMac, en
// ~/OpoAlert-claves/play.properties (o en la ruta de OPOALERT_PLAY_PROPERTIES).
val playProperties = Properties().apply {
    val path = System.getenv("OPOALERT_PLAY_PROPERTIES")
        ?: (System.getProperty("user.home") + "/OpoAlert-claves/play.properties")
    file(path).takeIf { it.exists() }?.inputStream()?.use { load(it) }
}

// Firebase Cloud Messaging (1.54.0): aviso silencioso cuando hay convocatorias
// nuevas. Datos de la app Android de Firebase en ~/OpoAlert-claves/firebase.properties
// (o en la ruta de OPOALERT_FIREBASE_PROPERTIES): appId, apiKey, projectId y
// senderId. Sin ellos la app funciona igual, pero sin aviso desde GitHub.
val firebaseProperties = Properties().apply {
    val path = System.getenv("OPOALERT_FIREBASE_PROPERTIES")
        ?: (System.getProperty("user.home") + "/OpoAlert-claves/firebase.properties")
    file(path).takeIf { it.exists() }?.inputStream()?.use { load(it) }
}
fun firebase(key: String) = "\"${firebaseProperties.getProperty(key, "").trim()}\""

// Identificadores de PRUEBA de Google: los usan la versión web y las pruebas.
val testAdmobApp = "ca-app-pub-3940256099942544~3347511713"
val testBanner = "ca-app-pub-3940256099942544/9214589741"
val testOpenAd = "ca-app-pub-3940256099942544/9257395921"
val testInterstitial = "ca-app-pub-3940256099942544/1033173712"

// El SDK de Meta se incluye únicamente en una compilación interna explícita.
val metaInstallTest = providers.gradleProperty("opoalertMetaInstallTest").orNull == "true"
val metaClientToken = providers.environmentVariable("OPOALERT_META_CLIENT_TOKEN").orNull?.trim().orEmpty()
if (metaInstallTest) {
    check(metaClientToken.isNotEmpty()) { "Falta OPOALERT_META_CLIENT_TOKEN para la prueba de instalaciones de Meta" }
}

android {
    namespace = "es.opoalert.app"
    compileSdk = 36

    defaultConfig {
        applicationId = "es.opoalert.app"
        minSdk = 26
        // Google Play exige API 36 a las apps nuevas desde el 31/08/2026.
        targetSdk = 36
        versionCode = 83
        versionName = "1.59.0"
        buildConfigField("String", "FCM_APP_ID", firebase("appId"))
        buildConfigField("String", "FCM_API_KEY", firebase("apiKey"))
        buildConfigField("String", "FCM_PROJECT_ID", firebase("projectId"))
        buildConfigField("String", "FCM_SENDER_ID", firebase("senderId"))
    }

    // Firma fija de OpoAlert: sin ella cada compilación sale con una firma distinta
    // y Android obliga a desinstalar (y perder favoritos) en cada actualización.
    // La clave no está en el repositorio: en GitHub llega por secretos y en local
    // por las variables OPOALERT_KEYSTORE y OPOALERT_KEY_PASSWORD.
    val keystore = System.getenv("OPOALERT_KEYSTORE")?.let { file(it) }?.takeIf { it.exists() }
    signingConfigs {
        if (keystore != null) {
            create("opoalert") {
                storeFile = keystore
                storePassword = System.getenv("OPOALERT_KEY_PASSWORD")
                keyAlias = "opoalert"
                keyPassword = System.getenv("OPOALERT_KEY_PASSWORD")
            }
        }
        // Clave de SUBIDA a Google Play (Google firma la app final con la suya).
        playProperties.getProperty("storeFile")?.let { path ->
            create("play") {
                storeFile = file(path)
                storePassword = playProperties.getProperty("storePassword")
                keyAlias = playProperties.getProperty("keyAlias")
                keyPassword = playProperties.getProperty("keyPassword")
            }
        }
    }

    buildFeatures {
        buildConfig = true
    }

    // Dos canales: «web» (la APK de GitHub Pages, con aviso de versiones nuevas) y
    // «play» (Google Play: se actualiza por la tienda y lleva los anuncios reales).
    flavorDimensions += "canal"
    productFlavors {
        create("web") {
            dimension = "canal"
            buildConfigField("boolean", "SELF_UPDATE", "true")
            // Sin Google Play no hay cobro: las alertas son gratis en esta versión.
            buildConfigField("boolean", "BILLING", "false")
            buildConfigField("String", "ADMOB_BANNER", "\"$testBanner\"")
            buildConfigField("String", "ADMOB_OPEN_AD", "\"$testOpenAd\"")
            buildConfigField("String", "ADMOB_INTERSTITIAL", "\"$testInterstitial\"")
            buildConfigField("String", "REVIEW_CODE_SHA256", "\"\"")
            manifestPlaceholders["admobAppId"] = testAdmobApp
        }
        create("play") {
            dimension = "canal"
            // Google Play no permite que la app se actualice fuera de la tienda.
            buildConfigField("boolean", "SELF_UPDATE", "false")
            // Premium se paga con Google Play Billing (suscripción opoalert_premium).
            buildConfigField("boolean", "BILLING", "true")
            buildConfigField("String", "ADMOB_BANNER", "\"${playProperties.getProperty("admobBanner", testBanner)}\"")
            buildConfigField("String", "ADMOB_OPEN_AD", "\"${playProperties.getProperty("admobOpenAd", testOpenAd)}\"")
            // Opcional: sin admobInterstitial en play.properties no hay intersticial.
            buildConfigField("String", "ADMOB_INTERSTITIAL", "\"${playProperties.getProperty("admobInterstitial", "")}\"")
            // Código para los revisores de Google Play: en la app solo va su huella SHA-256.
            buildConfigField("String", "REVIEW_CODE_SHA256",
                "\"${playProperties.getProperty("reviewCodeSha256", "")}\"")
            manifestPlaceholders["admobAppId"] = playProperties.getProperty("admobAppId", testAdmobApp)
        }
    }

    buildTypes {
        debug {
            signingConfigs.findByName("opoalert")?.let { signingConfig = it }
        }
        if (metaInstallTest) {
            create("metaInstallTest") {
                initWith(getByName("debug"))
                matchingFallbacks += "debug"
                resValue("string", "opoalert_meta_client_token", metaClientToken)
            }
        }
        release {
            isMinifyEnabled = false
            signingConfigs.findByName("play")?.let { signingConfig = it }
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
}

if (metaInstallTest) {
    androidComponents {
        beforeVariants(selector().withBuildType("metaInstallTest").withFlavor("canal" to "web")) {
            it.enable = false
        }
    }
}

dependencies {
    if (metaInstallTest) {
        add("metaInstallTestImplementation", "com.facebook.android:facebook-core:19.0.0")
    }
    implementation("org.jsoup:jsoup:1.18.3")
    implementation("androidx.work:work-runtime-ktx:2.9.1")
    implementation("androidx.core:core-ktx:1.15.0")
    // Play avisa de que fragment 1.1.0 (lo traen los servicios de Google) está obsoleta.
    implementation("androidx.fragment:fragment:1.8.9")
    testImplementation("junit:junit:4.13.2")
    // org.json de Android está vacío en las pruebas locales.
    testImplementation("org.json:json:20240303")
    implementation("com.google.android.gms:play-services-ads:25.5.0")
    implementation("com.google.android.ump:user-messaging-platform:4.0.0")
    implementation("com.android.billingclient:billing-ktx:8.0.0")
    implementation("com.google.firebase:firebase-messaging:24.1.2")
    // Valoración y aviso de versión nueva de Google Play (1.57.0).
    implementation("com.google.android.play:review-ktx:2.0.2")
    implementation("com.google.android.play:app-update-ktx:2.1.0")
}

// Nunca se sube a Google Play una versión con anuncios de prueba ni sin firmar.
tasks.matching { it.name == "bundlePlayRelease" || it.name == "assemblePlayRelease" }.configureEach {
    doFirst {
        val missing = listOf("storeFile", "admobAppId", "admobBanner", "admobOpenAd", "reviewCodeSha256")
            .filter { playProperties.getProperty(it).isNullOrBlank() }
        check(missing.isEmpty()) { "Faltan datos en ~/OpoAlert-claves/play.properties: $missing" }
        check(listOf("admobAppId", "admobBanner", "admobOpenAd", "admobInterstitial").none {
            (playProperties.getProperty(it) ?: "").startsWith("ca-app-pub-3940256099942544")
        }) { "La versión de Google Play no puede llevar identificadores de PRUEBA de AdMob" }
    }
}
