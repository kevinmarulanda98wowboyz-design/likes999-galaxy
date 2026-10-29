package com.kevin999.likes.data

import com.squareup.moshi.Moshi
import com.squareup.moshi.kotlin.reflect.KotlinJsonAdapterFactory
import okhttp3.Interceptor
import okhttp3.OkHttpClient
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.Retrofit
import retrofit2.converter.moshi.MoshiConverterFactory
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.POST
import retrofit2.http.Path
import retrofit2.http.Query
import java.util.concurrent.TimeUnit

interface LikesApi {
    @GET("health")
    suspend fun health(): HealthDto

    @GET("api/providers")
    suspend fun providers(): List<ProviderDto>

    @POST("api/requests")
    suspend fun submit(@Body payload: LikeRequestPayload): SubmitResponseDto

    /**
     * Read-only profile/region lookup. Sends only the UID and never changes
     * any state on the backend.
     */
    @POST("api/resolve")
    suspend fun resolve(@Body payload: ResolvePayload): ResolveResponseDto

    /**
     * Full normalized profile lookup. Read-only. `region` may be null, in which
     * case the backend reports an explicit "region required" outcome rather
     * than guessing.
     */
    @POST("api/profile")
    suspend fun profile(@Body payload: ProfileRequestPayload): ProfileResponseDto

    /**
     * Read-only UID scan (M69). Returns a flat profile view with an explicit
     * region status. It never dispatches a like and carries no credential.
     */
    @POST("api/scan")
    suspend fun scan(@Body payload: ScanPayload): ProfileScanDto

    /** Search the local item catalog. Read-only. */
    @GET("api/catalog/search")
    suspend fun catalogSearch(
        @Query("q") query: String = "",
        @Query("slot") slot: String? = null,
        @Query("category") category: String? = null,
        @Query("rarity") rarity: String? = null,
        @Query("limit") limit: Int = 30,
        @Query("offset") offset: Int = 0,
    ): CatalogSearchDto

    /** Catalog provenance and counts. Read-only. */
    @GET("api/catalog/stats")
    suspend fun catalogStats(): CatalogStatsDto

    @GET("api/requests")
    suspend fun listRequests(
        @Query("limit") limit: Int = 50,
        @Query("region") region: String? = null,
    ): List<LikeRequestDto>

    @GET("api/requests/{id}")
    suspend fun getRequest(@Path("id") id: Long): LikeRequestDto
}

object ApiFactory {
    /**
     * Builds the Retrofit client.
     *
     * No API key or secret is embedded in the APK: the key is supplied at
     * runtime by the operator and attached per request. Our own backend holds
     * any provider credentials, never the app.
     *
     * The key is added as an `X-API-Key` header and is **not** logged: logging
     * is restricted to BASIC level (method + URL), which never prints headers.
     */
    fun create(
        baseUrl: String,
        apiKeyProvider: () -> String? = { null },
        enableLogging: Boolean = false,
    ): LikesApi {
        val normalized = if (baseUrl.endsWith("/")) baseUrl else "$baseUrl/"

        val logging = HttpLoggingInterceptor().apply {
            // BASIC logs request/response lines only. HEADERS/BODY could leak the
            // API key, so those levels are never used here.
            level = if (enableLogging) HttpLoggingInterceptor.Level.BASIC
            else HttpLoggingInterceptor.Level.NONE
        }

        val authInterceptor = Interceptor { chain ->
            val key = apiKeyProvider()?.trim()
            val request = if (key.isNullOrEmpty()) {
                chain.request()
            } else {
                chain.request().newBuilder()
                    .header("X-API-Key", key)
                    .build()
            }
            chain.proceed(request)
        }

        val client = OkHttpClient.Builder()
            .addInterceptor(authInterceptor)
            .addInterceptor(logging)
            .connectTimeout(15, TimeUnit.SECONDS)
            .readTimeout(30, TimeUnit.SECONDS)
            .build()

        return Retrofit.Builder()
            .baseUrl(normalized)
            .client(client)
            .addConverterFactory(MoshiConverterFactory.create(moshi()))
            .build()
            .create(LikesApi::class.java)
    }

    /**
     * Moshi needs an adapter for every `@JsonClass(generateAdapter = true)` type.
     * This project does not run the KSP code generator, so the reflective
     * [KotlinJsonAdapterFactory] is registered explicitly. Without it, every
     * request fails with "Unable to create @Body converter".
     */
    private fun moshi(): Moshi = Moshi.Builder()
        .addLast(KotlinJsonAdapterFactory())
        .build()
}
