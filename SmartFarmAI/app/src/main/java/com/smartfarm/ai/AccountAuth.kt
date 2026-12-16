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
}

@Composable
fun AccountScreen(modifier:Modifier=Modifier) {
    val context=LocalContext.current;val scope=rememberCoroutineScope()
    var email by remember{mutableStateOf("")};var password by remember{mutableStateOf("")}
    var mode by remember{mutableStateOf("login")};var session by remember{mutableStateOf(SecureSessionStore.load(context))}
    var status by remember{mutableStateOf("")};var busy by remember{mutableStateOf(false)};var refreshFailed by remember{mutableStateOf(false)}
    LaunchedEffect(Unit) {
        val current=session
        status=when {
            !SupabaseEmailAuth.configured -> "الحساب اختياري. لم يُضبط خادم Supabase بعد؛ يظل التطبيق يعمل محلياً."
            current!=null && current.expiresAt<System.currentTimeMillis()+60_000L && current.refreshToken.isNotBlank() -> {
                try {
                    val renewed=SupabaseEmailAuth.refresh(current)
                    SecureSessionStore.save(context,renewed)
                    session=renewed
                    "تم تجديد جلسة الحساب بأمان."
                } catch(_:Exception) {
                    refreshFailed=true
                    "تعذر تجديد الجلسة حالياً. يمكنك متابعة العمل محلياً، ثم إعادة تسجيل الدخول عند توفر الإنترنت."
                }
            }
            current!=null && current.expiresAt<System.currentTimeMillis() -> "انتهت الجلسة؛ أعد تسجيل الدخول. بيانات المزرعة المحلية محفوظة."
            current!=null -> "الجلسة محفوظة مشفرة على هذا الجهاز."
            else -> "يمكنك متابعة استعمال المزرعة دون تسجيل الدخول."
        }
    }
    Column(modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),verticalArrangement=Arrangement.spacedBy(12.dp)) {
        Text("الحساب وربط الأجهزة",style=MaterialTheme.typography.headlineSmall)
        Card(Modifier.fillMaxWidth()){Column(Modifier.padding(14.dp),verticalArrangement=Arrangement.spacedBy(6.dp)){
            Text("الدخول اختياري",style=MaterialTheme.typography.titleMedium)
            Text("تعمل المزرعة دون إنترنت. تسجيل الدخول متاح اختيارياً؛ مزامنة بيانات المزرعة بين الأجهزة لم تُفعّل بعد، ولن تُحذف بيانات هذا الهاتف.")
            Text(if(SupabaseEmailAuth.configured)"إعداد الخادم: جاهز" else "إعداد الخادم: ينتظر رابط المشروع والمفتاح العام")
        }}
        if(session!=null) {
            Text("الحساب: "+session!!.email,style=MaterialTheme.typography.titleMedium)
            Button(enabled=!busy,onClick={busy=true;scope.launch{SupabaseEmailAuth.logout(session);SecureSessionStore.clear(context);session=null;refreshFailed=false;password="";status="انتهت الجلسة على هذا الجهاز. بيانات المزرعة لم تتغير.";busy=false}},modifier=Modifier.fillMaxWidth()){Text("تسجيل الخروج")}
            if(refreshFailed || session!!.expiresAt<System.currentTimeMillis()) {
                OutlinedButton(onClick={SecureSessionStore.clear(context);session=null;refreshFailed=false;password="";status="يمكنك تسجيل الدخول مجدداً عند توفر الاتصال."},modifier=Modifier.fillMaxWidth()){Text("إعادة تسجيل الدخول")}
            }
        } else if(!SupabaseEmailAuth.configured) {
            Text(status,color=MaterialTheme.colorScheme.error)
        } else {
            Row(horizontalArrangement=Arrangement.spacedBy(6.dp)){
                OutlinedButton(onClick={mode="login";status=""},modifier=Modifier.weight(1f)){Text("دخول")}
                OutlinedButton(onClick={mode="register";status=""},modifier=Modifier.weight(1f)){Text("حساب جديد")}
                OutlinedButton(onClick={mode="recover";status=""},modifier=Modifier.weight(1f)){Text("استعادة")}
            }
            OutlinedTextField(email,{email=it;status=""},modifier=Modifier.fillMaxWidth(),label={Text("البريد الإلكتروني")},singleLine=true)
            if(mode!="recover")OutlinedTextField(password,{password=it;status=""},modifier=Modifier.fillMaxWidth(),label={Text("كلمة المرور")},visualTransformation=PasswordVisualTransformation(),singleLine=true)
            Button(enabled=!busy,onClick={
                val e=email.trim()
                if(!android.util.Patterns.EMAIL_ADDRESS.matcher(e).matches())status="أدخل بريداً إلكترونياً صحيحاً."
                else if(mode!="recover"&&password.length<8)status="كلمة المرور يجب أن تكون 8 أحرف على الأقل."
                else {busy=true;status="جارٍ الاتصال…";scope.launch{
                    try {
                        when(mode){
                            "login"->{val s=SupabaseEmailAuth.login(e,password);SecureSessionStore.save(context,s);session=s;status="تم تسجيل الدخول وحفظ الجلسة بتشفير Android Keystore."}
                            "register"->{val s=SupabaseEmailAuth.register(e,password);if(s!=null){SecureSessionStore.save(context,s);session=s;status="تم إنشاء الحساب وتسجيل الدخول."}else status="أُرسل طلب التسجيل. تحقق من بريدك ثم سجّل الدخول."}
                            else->{SupabaseEmailAuth.recover(e);status="إذا كان البريد مسجلاً فستصلك رسالة استعادة."}
                        }
                    }catch(ex:Exception){status=ex.message?:"تعذر إكمال الطلب."}
                    busy=false
                }}
            },modifier=Modifier.fillMaxWidth()){Text(if(busy)"يرجى الانتظار…" else when(mode){"login"->"تسجيل الدخول";"register"->"إنشاء الحساب";else->"إرسال رابط الاستعادة"})}
        }
        if(status.isNotBlank())Text(status)
        Text("كلمات مرور الكاميرات وأسرار الأجهزة ونموذج الذكاء الاصطناعي المحلي لا تُرفع إلى الحساب.",style=MaterialTheme.typography.bodySmall)
    }
}
