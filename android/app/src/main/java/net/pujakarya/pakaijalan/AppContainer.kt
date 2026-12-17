package net.pujakarya.pakaijalan

import android.content.Context
import java.io.File
import java.util.concurrent.TimeUnit
import net.pujakarya.pakaijalan.data.FeedRepository
import net.pujakarya.pakaijalan.data.local.AlertStore
import net.pujakarya.pakaijalan.data.local.JsonCache
import net.pujakarya.pakaijalan.data.local.LocalFixStore
import net.pujakarya.pakaijalan.data.local.SuggestionStore
import net.pujakarya.pakaijalan.data.update.UpdateManager
import net.pujakarya.pakaijalan.data.local.SyncLogStore
import net.pujakarya.pakaijalan.data.local.WatchlistStore
import net.pujakarya.pakaijalan.data.remote.FeedApi
import okhttp3.Cache
import okhttp3.Interceptor
import okhttp3.OkHttpClient
import retrofit2.Retrofit

/** Manual dependency container (tiny app, no DI framework needed). */
class AppContainer(context: Context) {
    private val appContext = context.applicationContext

    private val userAgent = Interceptor { chain ->
        chain.proceed(
            chain.request().newBuilder()
                .header("User-Agent", "PakaiJalan/${BuildConfig.VERSION_NAME} (Android; +https://github.com/anggada-pujakarya/pakai-jalan)")
                .build()
        )
    }

    val httpClient: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(30, TimeUnit.SECONDS)
        .cache(Cache(File(appContext.cacheDir, "http"), 8L * 1024 * 1024))
        .addInterceptor(userAgent)
        .build()

    /** Images come from many publisher CDNs; a browser-like UA avoids hotlink blocks. */
    val imageHttpClient: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(30, TimeUnit.SECONDS)
        .addInterceptor(
            Interceptor { chain ->
                chain.proceed(
                    chain.request().newBuilder()
                        .header("User-Agent", "Mozilla/5.0 (Linux; Android 16) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36")
                        .build()
                )
            }
        )
        .build()

    private val retrofit: Retrofit = Retrofit.Builder()
        .baseUrl(BuildConfig.FEED_BASE_URL)
        .client(httpClient)
        .build()

    val api: FeedApi = retrofit.create(FeedApi::class.java)
    val cache = JsonCache(appContext)
    val repository = FeedRepository(api, cache)
    val watchlist = WatchlistStore(appContext)
    val fixes = LocalFixStore(appContext)
    val syncLog = SyncLogStore(appContext)
    val suggestions = SuggestionStore(appContext)
    val updates = UpdateManager(appContext, httpClient)
    val alertStore = AlertStore(appContext)
}
