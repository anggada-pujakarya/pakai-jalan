package net.pujakarya.pakaijalan

import android.app.Application
import coil.ImageLoader
import coil.ImageLoaderFactory

class PakaiJalanApplication : Application(), ImageLoaderFactory {
    lateinit var container: AppContainer
        private set

    override fun onCreate() {
        super.onCreate()
        container = AppContainer(this)
    }

    override fun newImageLoader(): ImageLoader =
        ImageLoader.Builder(this)
            .okHttpClient { container.imageHttpClient }
            .crossfade(true)
            .respectCacheHeaders(false) // keep images on disk for offline browsing
            .build()
}
