plugins { id("com.android.application"); id("org.jetbrains.kotlin.android") }

val ver = (project.findProperty("anaiVersion") as String?) ?: "1.0.0"
val build = ((project.findProperty("anaiBuild") as String?) ?: "1").toInt()

android {
    namespace = "com.angroup.anai.alerts"
    compileSdk = 34
    defaultConfig {
        applicationId = "com.angroup.anai.alerts"
        minSdk = 26
        targetSdk = 34
        versionCode = build
        versionName = ver
    }
    signingConfigs {
        create("release") {
            val ks = System.getenv("KS_FILE")
            if (ks != null && file(ks).exists()) {
                storeFile = file(ks); storePassword = System.getenv("KS_PASS"); keyAlias = "upload"; keyPassword = System.getenv("KS_PASS")
            }
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName("release")
        }
    }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
    kotlinOptions { jvmTarget = "17" }
    packaging { resources { excludes += setOf("META-INF/LICENSE*", "META-INF/NOTICE*", "META-INF/DEPENDENCIES", "META-INF/*.kotlin_module") } }
    lint { abortOnError = false; checkReleaseBuilds = false }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.recyclerview:recyclerview:1.3.2")
    implementation("androidx.work:work-runtime-ktx:2.9.1")
    implementation("androidx.security:security-crypto:1.1.0-alpha06")
    implementation("com.sun.mail:android-mail:1.6.7")
    implementation("com.sun.mail:android-activation:1.6.7")
}
