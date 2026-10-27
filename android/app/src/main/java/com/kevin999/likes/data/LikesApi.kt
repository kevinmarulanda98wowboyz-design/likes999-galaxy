package com.kevin999.likes.data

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
     * Builds the Retrofit client. No API key or secret is embedded: the Android
     * app talks only to our own backend, which holds any provider credentials.
     */
    fun create(baseUrl: String, enableLogging: Boolean = false): LikesApi {
        val normalized = if (baseUrl.endsWith("/")) baseUrl else "$baseUrl/"

        val logging = HttpLoggingInterceptor().apply {
            level = if (enableLogging) HttpLoggingInterceptor.Level.BASIC
            else HttpLoggingInterceptor.Level.NONE
        }

        val client = OkHttpClient.Builder()
            .addInterceptor(logging)
            .connectTimeout(15, TimeUnit.SECONDS)
            .readTimeout(30, TimeUnit.SECONDS)
            .build()

        return Retrofit.Builder()
            .baseUrl(normalized)
            .client(client)
            .addConverterFactory(MoshiConverterFactory.create())
            .build()
            .create(LikesApi::class.java)
    }
}
