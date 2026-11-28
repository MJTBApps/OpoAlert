package es.opoalert.app

import android.app.Application
import com.facebook.FacebookSdk
import com.facebook.appevents.AppEventsLogger

class MetaInstallTestApplication : Application() {
    @Suppress("DEPRECATION")
    override fun onCreate() {
        super.onCreate()
        FacebookSdk.sdkInitialize(this)
        FacebookSdk.fullyInitialize()
        AppEventsLogger.activateApp(this)
        AppEventsLogger.newLogger(this).flush()
    }
}
