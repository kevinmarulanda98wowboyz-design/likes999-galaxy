# Keep Moshi models and Retrofit interfaces used via reflection.
-keep class com.kevin999.likes.data.** { *; }
-keepattributes Signature
-keepattributes *Annotation*
-dontwarn okhttp3.**
-dontwarn retrofit2.**
