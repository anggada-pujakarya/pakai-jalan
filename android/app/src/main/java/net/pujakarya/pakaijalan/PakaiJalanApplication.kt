package net.pujakarya.pakaijalan

import android.app.Application
import coil.ImageLoader
import coil.ImageLoaderFactory
import coil.decode.SvgDecoder

class PakaiJalanApplication : Application(), ImageLoaderFactory {
    lateinit var container: AppContainer
        private set

    override fun onCreate() {
        super.onCreate()
        container = AppContainer(this)
        // automatic updates at 07:00 and 19:00 Jakarta time (no update on app open)
        net.pujakarya.pakaijalan.data.sync.SyncScheduler.ensure(this)
    }

    override fun newImageLoader(): ImageLoader =
        ImageLoader.Builder(this)
            .okHttpClient { container.imageHttpClient }
            .components { add(SvgDecoder.Factory()) }
            .crossfade(true)
            .respectCacheHeaders(false) // keep images on disk for offline browsing
            .build()
}
