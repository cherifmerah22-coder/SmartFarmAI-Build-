package com.smartfarm.ai

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

data class SmartFarmSession(val accessToken:String,val refreshToken:String,val email:String,val expiresAt:Long)

object SecureSessionStore {
    private const val alias = "smartfarmai.auth.session.v1"
    private const val prefs = "smartfarmai_secure_session"
    private fun key(): SecretKey {
        val ks=KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (ks.getKey(alias,null) as? SecretKey)?.let { return it }
        val gen=KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES,"AndroidKeyStore")
        gen.init(KeyGenParameterSpec.Builder(alias,KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setRandomizedEncryptionRequired(true).build())
        return gen.generateKey()
    }
    fun save(c:Context,s:SmartFarmSession) {
        val plain=JSONObject().put("a",s.accessToken).put("r",s.refreshToken).put("e",s.email).put("x",s.expiresAt).toString().toByteArray()
        val cipher=Cipher.getInstance("AES/GCM/NoPadding");cipher.init(Cipher.ENCRYPT_MODE,key())
        val packed=cipher.iv+cipher.doFinal(plain)
        c.getSharedPreferences(prefs,Context.MODE_PRIVATE).edit().putString("session",Base64.encodeToString(packed,Base64.NO_WRAP)).apply()
    }
    fun load(c:Context):SmartFarmSession?=try {
        val packed=Base64.decode(c.getSharedPreferences(prefs,Context.MODE_PRIVATE).getString("session",null),Base64.NO_WRAP)
        if(packed.size<=12) null else {
            val cipher=Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.DECRYPT_MODE,key(),GCMParameterSpec(128,packed.copyOfRange(0,12)))
            val j=JSONObject(String(cipher.doFinal(packed.copyOfRange(12,packed.size))))
            SmartFarmSession(j.getString("a"),j.getString("r"),j.optString("e"),j.optLong("x"))
        }
    } catch(_:Exception){null}
    fun clear(c:Context){c.getSharedPreferences(prefs,Context.MODE_PRIVATE).edit().remove("session").apply()}
}

object SupabaseEmailAuth {
    val configured get()=BuildConfig.SUPABASE_URL.startsWith("https://") && BuildConfig.SUPABASE_ANON_KEY.isNotBlank()
    private fun post(path:String,body:JSONObject,bearer:String?=null):JSONObject {
        if(!configured) throw IllegalStateException("لم يتم إعداد خدمة الحسابات بعد.")
        val c=URL(BuildConfig.SUPABASE_URL.trimEnd('/')+path).openConnection() as HttpURLConnection
        c.requestMethod="POST";c.connectTimeout=15000;c.readTimeout=20000;c.doOutput=true
        c.setRequestProperty("apikey",BuildConfig.SUPABASE_ANON_KEY)
        c.setRequestProperty("Authorization","Bearer "+(bearer?:BuildConfig.SUPABASE_ANON_KEY))
        c.setRequestProperty("Content-Type","application/json");c.setRequestProperty("Accept","application/json")
        return try {
            c.outputStream.use{it.write(body.toString().toByteArray(Charsets.UTF_8))}
            val code=c.responseCode;val stream=if(code in 200..299)c.inputStream else c.errorStream
            val raw=stream?.bufferedReader()?.use{it.readText()}.orEmpty()
            val j=try{JSONObject(raw)}catch(_:Exception){JSONObject()}
            if(code !in 200..299) throw IllegalStateException(j.optString("msg").ifBlank{j.optString("message").ifBlank{j.optString("error_description").ifBlank{"HTTP "+code}}})
            j
        } finally {c.disconnect()}
    }
    private fun parse(j:JSONObject,email:String):SmartFarmSession? {
        val token=j.optString("access_token");if(token.isBlank())return null
        val user=j.optJSONObject("user")
        return SmartFarmSession(token,j.optString("refresh_token"),user?.optString("email")?.ifBlank{email}?:email,
            System.currentTimeMillis()+j.optLong("expires_in",3600)*1000L)
    }
    suspend fun login(email:String,password:String)=withContext(Dispatchers.IO){
        parse(post("/auth/v1/token?grant_type=password",JSONObject().put("email",email).put("password",password)),email)
            ?:throw IllegalStateException("لم يرجع الخادم جلسة دخول.")
    }
    suspend fun register(email:String,password:String)=withContext(Dispatchers.IO){
        parse(post("/auth/v1/signup",JSONObject().put("email",email).put("password",password)),email)
    }
    suspend fun recover(email:String)=withContext(Dispatchers.IO){post("/auth/v1/recover",JSONObject().put("email",email))}
    suspend fun refresh(session:SmartFarmSession)=withContext(Dispatchers.IO){
        if(session.refreshToken.isBlank()) throw IllegalStateException("لا يوجد رمز تحديث للجلسة؛ سجّل الدخول مجدداً.")
        parse(post("/auth/v1/token?grant_type=refresh_token",
            JSONObject().put("refresh_token",session.refreshToken)),session.email)
            ?:throw IllegalStateException("تعذر تجديد الجلسة؛ سجّل الدخول مجدداً.")
    }
    suspend fun logout(s:SmartFarmSession?)=withContext(Dispatchers.IO){
        if(s!=null&&configured)try{post("/auth/v1/logout",JSONObject(),s.accessToken)}catch(_:Exception){}
    }
    suspend fun sendEmailCode(email:String,createUser:Boolean)=withContext(Dispatchers.IO){
        post("/auth/v1/otp",JSONObject().put("email",email).put("create_user",createUser))
    }
    suspend fun verifyEmailCode(email:String,code:String,type:String)=withContext(Dispatchers.IO){
        parse(post("/auth/v1/verify",JSONObject().put("email",email).put("token",code).put("type",type)),email)
            ?:throw IllegalStateException("لم يرجع الخادم جلسة دخول. تحقق من الرمز أو إعداد قالب البريد.")
    }

}
@Composable
fun AccountScreen(modifier:Modifier=Modifier) {
    val context=LocalContext.current
    val scope=rememberCoroutineScope()
    var email by remember{mutableStateOf("")}
    var code by remember{mutableStateOf("")}
    var mode by remember{mutableStateOf("login")}
    var verifyType by remember{mutableStateOf("email")}
    var session by remember{mutableStateOf(SecureSessionStore.load(context))}
    var status by remember{mutableStateOf("")}
    var busy by remember{mutableStateOf(false)}
    var refreshFailed by remember{mutableStateOf(false)}
    LaunchedEffect(Unit) {
        val current=session
        status=when {
            !SupabaseEmailAuth.configured -> "الحساب السحابي غير مهيأ بعد. يمكنك متابعة العمل محلياً دون إنترنت."
            current!=null && current.expiresAt<System.currentTimeMillis()+60_000L && current.refreshToken.isNotBlank() -> {
                try {
                    val renewed=SupabaseEmailAuth.refresh(current)
                    SecureSessionStore.save(context,renewed);session=renewed
                    "تم تجديد جلسة الحساب بأمان."
                } catch(_:Exception) {
                    refreshFailed=true
                    "تعذر تجديد الجلسة حالياً. يمكنك متابعة العمل محلياً."
                }
            }
            current!=null && current.expiresAt<System.currentTimeMillis() -> "انتهت الجلسة؛ أعد تسجيل الدخول. بيانات المزرعة المحلية محفوظة."
            current!=null -> "الجلسة محفوظة مشفرة على هذا الجهاز."
            else -> "يمكنك متابعة استعمال المزرعة دون تسجيل الدخول."
        }
    }
    Column(modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(18.dp),
        verticalArrangement=Arrangement.spacedBy(14.dp)) {
        Card(Modifier.fillMaxWidth(),colors=CardDefaults.cardColors(containerColor=MaterialTheme.colorScheme.surface)) {
            Column(Modifier.fillMaxWidth().padding(20.dp),horizontalAlignment=androidx.compose.ui.Alignment.CenterHorizontally,
                verticalArrangement=Arrangement.spacedBy(8.dp)) {
                Text("🌱",style=MaterialTheme.typography.displaySmall)
                Text("SmartFarmAI",style=MaterialTheme.typography.headlineMedium,color=MaterialTheme.colorScheme.primary)
                Text("مزرعتك الذكية في مكان واحد",style=MaterialTheme.typography.bodyMedium)
            }
        }
        if(session!=null) {
            Text("الحساب وربط الأجهزة",style=MaterialTheme.typography.headlineSmall)
            Text("البريد الإلكتروني: "+session!!.email,style=MaterialTheme.typography.titleMedium)
            Text(status,style=MaterialTheme.typography.bodyMedium)
            Button(enabled=!busy,onClick={
                busy=true;scope.launch {
                    SupabaseEmailAuth.logout(session)
                    SecureSessionStore.clear(context);session=null;refreshFailed=false
                    status="تم تسجيل الخروج من هذا الجهاز. بيانات المزرعة المحلية محفوظة."
                    busy=false
                }
            },modifier=Modifier.fillMaxWidth()){Text("تسجيل الخروج")}
            if(refreshFailed) OutlinedButton(onClick={SecureSessionStore.clear(context);session=null;refreshFailed=false},
                modifier=Modifier.fillMaxWidth()){Text("إعادة تسجيل الدخول")}
        } else {
            Text(if(mode=="verify")"تحقق من بريدك الإلكتروني" else "مرحباً بك",
                style=MaterialTheme.typography.headlineSmall)
            Text(if(mode=="verify")"أدخل رمز التحقق الذي أرسلناه إلى بريدك." else
                "سجّل الدخول أو أنشئ حساباً. يمكنك استعمال المزرعة دون اتصال بالإنترنت.",
                style=MaterialTheme.typography.bodyMedium)
            if(mode!="verify") {
                Text("الدخول اختياري", style=MaterialTheme.typography.labelLarge,
                    color=MaterialTheme.colorScheme.secondary)
                Text("مزامنة بيانات المزرعة بين الأجهزة لم تُفعّل بعد",
                    style=MaterialTheme.typography.bodySmall)
                Text(
                    if (SupabaseEmailAuth.configured) "خدمة الحسابات مهيأة؛ يمكنك تسجيل الدخول بالبريد."
                    else "خدمة الحسابات غير مهيأة بعد؛ يلزم إعداد رابط Supabase والمفتاح العام.",
                    style=MaterialTheme.typography.bodySmall,
                    color=if(SupabaseEmailAuth.configured) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.error
                )
            }
            if(mode!="verify") {
                Row(horizontalArrangement=Arrangement.spacedBy(8.dp)) {
                    FilterChip(selected=mode=="login",onClick={mode="login";status=""},label={Text("تسجيل الدخول")})
                    FilterChip(selected=mode=="register",onClick={mode="register";status=""},label={Text("إنشاء حساب")})
                }
                OutlinedTextField(value=email,onValueChange={email=it.trim();status=""},
                    modifier=Modifier.fillMaxWidth(),label={Text("البريد الإلكتروني")},
                    placeholder={Text("example@email.com")},singleLine=true)
                Button(enabled=!busy,onClick={
                    val e=email.trim()
                    if(!android.util.Patterns.EMAIL_ADDRESS.matcher(e).matches()) status="أدخل بريداً إلكترونياً صحيحاً."
                    else if(!SupabaseEmailAuth.configured) status="خدمة الحسابات غير مهيأة بعد؛ العمل المحلي متاح."
                    else {
                        busy=true;status="جارٍ إرسال رمز التحقق…"
                        scope.launch {
                            try {
                                SupabaseEmailAuth.sendEmailCode(e,mode=="register")
                                verifyType=if(mode=="register")"signup" else "email"
                                mode="verify"
                                status="أرسلنا رمز التحقق إلى بريدك الإلكتروني."
                            } catch(ex:Exception){status=ex.message?:"تعذر إرسال الرمز."}
                            busy=false
                        }
                    }
                },modifier=Modifier.fillMaxWidth()){Text(if(busy)"يرجى الانتظار…" else "متابعة بالبريد الإلكتروني")}
            } else {
                Text(email,style=MaterialTheme.typography.titleMedium,color=MaterialTheme.colorScheme.secondary)
                OutlinedTextField(value=code,onValueChange={code=it.filter{ch->ch.isDigit()}.take(8)},
                    modifier=Modifier.fillMaxWidth(),label={Text("رمز التحقق")},singleLine=true)
                Button(enabled=!busy,onClick={
                    if(code.length<6) status="أدخل رمز التحقق كاملاً."
                    else {
                        busy=true;status="جارٍ التحقق من الرمز…"
                        scope.launch {
                            try {
                                val s=SupabaseEmailAuth.verifyEmailCode(email.trim(),code.trim(),verifyType)
                                SecureSessionStore.save(context,s);session=s
                                status="تم التحقق وتسجيل الدخول بنجاح."
                            } catch(ex:Exception){status=ex.message?:"تعذر التحقق من الرمز."}
                            busy=false
                        }
                    }
                },modifier=Modifier.fillMaxWidth()){Text(if(busy)"يرجى الانتظار…" else "تأكيد الرمز")}
                TextButton(onClick={mode="login";code="";status=""}){Text("العودة إلى البريد الإلكتروني")}
            }
            if(status.isNotBlank()) Text(status,color=if(status.contains("تعذر")||status.contains("غير مهيأ"))MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.secondary)
        }
        Card(Modifier.fillMaxWidth(),colors=CardDefaults.cardColors(containerColor=MaterialTheme.colorScheme.surfaceVariant)) {
            Row(Modifier.padding(14.dp),horizontalArrangement=Arrangement.spacedBy(10.dp)) {
                Text("🛡️")
                Text("بيانات المزرعة تبقى محفوظة محلياً. مزامنة الأجهزة تتطلب إعداد خادم الحسابات وربط قاعدة البيانات.",
                    style=MaterialTheme.typography.bodySmall)
            }
        }
        Text("لا تُرفع كلمات مرور الكاميرات أو أسرار الأجهزة إلى الحساب.",
            style=MaterialTheme.typography.bodySmall,color=MaterialTheme.colorScheme.onSurfaceVariant)
    }
}
