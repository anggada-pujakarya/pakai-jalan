package net.pujakarya.pakaijalan.data.remote

import okhttp3.ResponseBody
import retrofit2.http.GET

/** Static JSON feeds published by the GitHub Actions crawler (BuildConfig.FEED_BASE_URL). */
interface FeedApi {
    @GET("feed.json")
    suspend fun feed(): ResponseBody

    @GET("other_local.json")
    suspend fun otherLocal(): ResponseBody

    @GET("brands_index.json")
    suspend fun brands(): ResponseBody

    @GET("meta.json")
    suspend fun meta(): ResponseBody

    /** EVENTS + brand-wide deals (newer feeds only). */
    @GET("brand_news.json")
    suspend fun brandNews(): ResponseBody

    /** GET IT BIG brand guide (big-size index). */
    @GET("bigsize_index.json")
    suspend fun bigGuide(): ResponseBody

    /** Cards and events seen in the last 90 days (for search and brand pages). */
    @GET("archive.json")
    suspend fun archive(): ResponseBody

    /** Brands suggested in the app and their status. */
    @GET("brand_requests.json")
    suspend fun brandRequests(): ResponseBody
}
