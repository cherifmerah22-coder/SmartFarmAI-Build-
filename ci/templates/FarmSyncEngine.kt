package com.smartfarm.ai

import android.content.ContentValues
import android.content.Context
import android.database.Cursor
import android.database.sqlite.SQLiteDatabase
import androidx.sqlite.db.SupportSQLiteDatabase
import com.smartfarm.ai.data.FarmDatabase
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.util.UUID

data class FarmSyncResult(val pushed: Int, val pulled: Int, val pending: Int, val farmId: String)

/** Offline-first sync for farm records. Camera credentials and local photo URIs are excluded. */
object FarmSyncEngine {
    private const val META_TABLE = "farm_sync_meta"
    private const val STATE_TABLE = "farm_sync_state"
    private val allowedTables = setOf("trees", "issues", "irrigation_logs", "poultry_records", "water_readings",
        "electrical_readings", "dog_records", "finance_records", "inventory_items", "tree_observations", "farm_tasks")

    private fun request(path: String, method: String, token: String, body: JSONObject? = null, prefer: String? = null): String {
        check(SupabaseEmailAuth.configured) { "إعداد Supabase غير مكتمل." }
        val c = URL(BuildConfig.SUPABASE_URL.trimEnd('/') + path).openConnection() as HttpURLConnection
        c.requestMethod = method
        c.connectTimeout = 15000
        c.readTimeout = 25000
        c.setRequestProperty("apikey", BuildConfig.SUPABASE_ANON_KEY)
        c.setRequestProperty("Authorization", "Bearer $token")
        c.setRequestProperty("Accept", "application/json")
        if (body != null) {
            c.doOutput = true
            c.setRequestProperty("Content-Type", "application/json")
            c.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
        }
        if (prefer != null) c.setRequestProperty("Prefer", prefer)
        return try {
            val code = c.responseCode
            val stream = if (code in 200..299) c.inputStream else c.errorStream
            val raw = stream?.bufferedReader()?.use { it.readText() }.orEmpty()
            if (code !in 200..299) {
                val err = try { JSONObject(raw) } catch (_: Exception) { JSONObject() }
                throw IllegalStateException(err.optString("message").ifBlank { err.optString("msg").ifBlank { "خادم المزامنة أعاد HTTP $code" } })
            }
            raw
        } finally { c.disconnect() }
    }

    private fun rpc(name: String, token: String, body: JSONObject) =
        request("/rest/v1/rpc/$name", "POST", token, body)

    private fun enc(value: String) = URLEncoder.encode(value, "UTF-8")

    private fun ensureLocalTables(db: SupportSQLiteDatabase) {
        db.execSQL("CREATE TABLE IF NOT EXISTS $META_TABLE (key TEXT PRIMARY KEY NOT NULL, value TEXT NOT NULL)")
        db.execSQL("CREATE TABLE IF NOT EXISTS $STATE_TABLE (entityType TEXT NOT NULL, localRecordId TEXT NOT NULL, remoteRecordId TEXT NOT NULL, remoteRevision INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(entityType, localRecordId), UNIQUE(remoteRecordId))")
        val done = db.query("SELECT value FROM $META_TABLE WHERE key='bootstrap_complete'").use { it.moveToFirst() }
        if (!done) {
            val tables = allowedTables.filter { it != "trees" } // Deterministic tree catalog is pulled; edited trees are queued by Room triggers.
            db.beginTransaction()
            try {
                tables.forEach { table ->
                    val exists = db.query("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", arrayOf(table)).use { it.moveToFirst() }
                    if (exists) db.execSQL("INSERT INTO farm_sync_outbox(entityType,recordId,operation,mutationId,createdAt) SELECT '$table',CAST(id AS TEXT),'UPSERT',lower(hex(randomblob(4)))||'-'||lower(hex(randomblob(2)))||'-4'||substr(lower(hex(randomblob(2))),2)||'-a'||substr(lower(hex(randomblob(2))),2)||'-'||lower(hex(randomblob(6))),CAST(strftime('%s','now') AS INTEGER)*1000 FROM $table")
                }
                val treeTableExists = db.query("SELECT 1 FROM sqlite_master WHERE type='table' AND name='trees'").use { it.moveToFirst() }
                if (treeTableExists) {
                    // FarmCatalog seeds the same deterministic tree IDs on every phone; don't upload untouched defaults as duplicate edits.
                    db.delete("farm_sync_outbox",
                        "entityType=? AND operation='UPSERT' AND recordId IN (SELECT CAST(id AS TEXT) FROM trees WHERE status=? AND notes='')",
                        arrayOf("trees", "غير مفحوصة"))
                }
                val marker = ContentValues().apply { put("key", "bootstrap_complete"); put("value", "1") }
                db.insert(META_TABLE, SQLiteDatabase.CONFLICT_REPLACE, marker)
                db.setTransactionSuccessful()
            } finally { db.endTransaction() }
        }
    }

    private fun metaValue(db: SupportSQLiteDatabase, key: String): String? =
        db.query("SELECT value FROM $META_TABLE WHERE key=?", arrayOf(key)).use {
            if (it.moveToFirst()) it.getString(0) else null
        }

    private fun bindLocalDatabase(db: SupportSQLiteDatabase, userId: String, farmId: String) {
        val previousUser = metaValue(db, "owner_user_id")
        val previousFarm = metaValue(db, "farm_id")
        if ((previousUser != null && previousUser != userId) || (previousFarm != null && previousFarm != farmId)) {
            throw IllegalStateException("قاعدة بيانات هذا الهاتف مرتبطة بحساب مزرعة آخر؛ أوقفنا المزامنة لحماية بيانات الحسابين.")
        }
        putMeta(db, "owner_user_id", userId)
        putMeta(db, "farm_id", farmId)
    }

    private fun bindLocalAccount(context: Context, email: String) {
        val prefs = context.getSharedPreferences("smartfarmai_farm_sync", Context.MODE_PRIVATE)
        val previous = prefs.getString("owner_email", null)
        if (previous != null && !previous.equals(email, ignoreCase = true)) {
            throw IllegalStateException("هذا الهاتف مرتبط بحساب آخر؛ أوقفنا المزامنة لمنع خلط بيانات حسابين مختلفين.")
        }
        if (previous == null) prefs.edit().putString("owner_email", email.trim().lowercase()).apply()
    }

    private fun deviceId(context: Context): String {
        val prefs = context.getSharedPreferences("smartfarmai_farm_sync", Context.MODE_PRIVATE)
        return prefs.getString("device_id", null) ?: UUID.randomUUID().toString().also {
            prefs.edit().putString("device_id", it).apply()
        }
    }

    private fun resolveFarm(token: String, userId: String): String {
        val query = "/rest/v1/farm_members?select=farm_id&user_id=eq." + enc(userId) + "&limit=1"
        val rows = JSONArray(request(query, "GET", token))
        if (rows.length() > 0) return rows.getJSONObject(0).getString("farm_id")
        return rpc("create_farm_workspace", token, JSONObject().put("farm_name", "مزرعتي")).trim().trim('"')
            .ifBlank { throw IllegalStateException("تعذر إنشاء مساحة المزرعة.") }
    }

    private fun registerDevice(token: String, farmId: String, userId: String, device: String) {
        val body = JSONObject().put("farm_id", farmId).put("user_id", userId)
            .put("device_key", device).put("device_label", "Android SmartFarmAI")
        request("/rest/v1/farm_devices?on_conflict=farm_id%2Cuser_id%2Cdevice_key", "POST", token, body,
            "resolution=merge-duplicates,return=minimal")
    }

    private fun putMeta(db: SupportSQLiteDatabase, key: String, value: String) {
        val v = ContentValues().apply { put("key", key); put("value", value) }
        db.insert(META_TABLE, SQLiteDatabase.CONFLICT_REPLACE, v)
    }

    private fun cursorPayload(c: Cursor): JSONObject {
        val out = JSONObject()
        for (i in 0 until c.columnCount) {
            val key = c.getColumnName(i)
            if (key == "id" || key == "photoUri") continue
            when (c.getType(i)) {
                Cursor.FIELD_TYPE_NULL -> out.put(key, JSONObject.NULL)
                Cursor.FIELD_TYPE_INTEGER -> out.put(key, c.getLong(i))
                Cursor.FIELD_TYPE_FLOAT -> out.put(key, c.getDouble(i))
                Cursor.FIELD_TYPE_BLOB -> continue
                else -> out.put(key, c.getString(i))
            }
        }
        return out
    }

    private fun localRow(db: SupportSQLiteDatabase, table: String, id: String): JSONObject? {
        require(table in allowedTables)
        return db.query("SELECT * FROM $table WHERE id=? LIMIT 1", arrayOf(id)).use {
            if (it.moveToFirst()) cursorPayload(it) else null
        }
    }

    private fun getState(db: SupportSQLiteDatabase, table: String, localId: String): Pair<String, Long>? =
        db.query("SELECT remoteRecordId,remoteRevision FROM $STATE_TABLE WHERE entityType=? AND localRecordId=?",
            arrayOf(table, localId)).use { if (it.moveToFirst()) it.getString(0) to it.getLong(1) else null }

    private fun saveState(db: SupportSQLiteDatabase, table: String, localId: String, remoteId: String, revision: Long) {
        val v = ContentValues().apply {
            put("entityType", table); put("localRecordId", localId); put("remoteRecordId", remoteId); put("remoteRevision", revision)
        }
        db.insert(STATE_TABLE, SQLiteDatabase.CONFLICT_REPLACE, v)
    }

    private data class Change(val id: Long, val table: String, val localId: String, val operation: String, val mutation: String)

    private fun pushPending(db: SupportSQLiteDatabase, token: String, farmId: String, device: String): Int {
        var count = 0
        repeat(20) {
            val batch = db.query("SELECT id,entityType,recordId,operation,mutationId FROM farm_sync_outbox ORDER BY id LIMIT 200").use { c ->
                buildList { while (c.moveToNext()) add(Change(c.getLong(0), c.getString(1), c.getString(2), c.getString(3), c.getString(4))) }
            }
            if (batch.isEmpty()) return count
            for (change in batch) {
                require(change.table in allowedTables) { "نوع سجل غير مدعوم: " + change.table }
                val prior = getState(db, change.table, change.localId)
                val remoteId = prior?.first ?: if (change.table == "trees") "trees:" + change.localId else device + ":" + change.table + ":" + change.localId
                val row = if (change.operation == "DELETE") null else localRow(db, change.table, change.localId)
                val deleted = change.operation == "DELETE" || row == null
                val payload = row ?: JSONObject()
                if (!deleted) payload.put("_local_key", change.localId)
                val body = JSONObject()
                    .put("target_farm", farmId)
                    .put("target_record_id", remoteId)
                    .put("target_mutation_id", change.mutation)
                    .put("target_entity_type", change.table)
                    .put("target_payload", payload)
                    .put("expected_revision", prior?.second ?: 0)
                    .put("target_device_id", device)
                    .put("target_deleted_at", if (deleted) java.time.Instant.now().toString() else JSONObject.NULL)
                val response = JSONArray(rpc("apply_farm_mutation", token, body))
                check(response.length() > 0) { "لم يؤكد الخادم حفظ التغيير." }
                val revision = response.getJSONObject(0).optLong("revision", (prior?.second ?: 0) + 1)
                db.beginTransaction()
                try {
                    saveState(db, change.table, change.localId, remoteId, revision)
                    db.delete("farm_sync_outbox", "id=?", arrayOf(change.id.toString()))
                    db.setTransactionSuccessful()
                } finally { db.endTransaction() }
                count++
            }
            if (batch.size < 200) return count
        }
        return count
    }

    private fun values(payload: JSONObject): ContentValues {
        val out = ContentValues()
        val keys = payload.keys()
        while (keys.hasNext()) {
            val key = keys.next()
            if (key == "_local_key" || key == "id" || key == "photoUri") continue
            when (val value = payload.opt(key)) {
                null, JSONObject.NULL -> out.putNull(key)
                is Boolean -> out.put(key, if (value) 1 else 0)
                is Int -> out.put(key, value)
                is Long -> out.put(key, value)
                is Double -> out.put(key, value)
                is Float -> out.put(key, value)
                else -> out.put(key, value.toString())
            }
        }
        return out
    }

    private fun pullChanges(db: SupportSQLiteDatabase, token: String, farmId: String): Int {
        var pulled = 0
        var cursorTime = db.query("SELECT value FROM $META_TABLE WHERE key='cursor_updated_at'").use { if (it.moveToFirst()) it.getString(0) else null }
        var cursorId = db.query("SELECT value FROM $META_TABLE WHERE key='cursor_record_id'").use { if (it.moveToFirst()) it.getString(0) else "" }
        repeat(20) {
            val args = JSONObject().put("target_farm", farmId)
                .put("cursor_updated_at", cursorTime ?: JSONObject.NULL)
                .put("cursor_record_id", cursorId)
                .put("requested_limit", 500)
            val page = JSONArray(rpc("get_farm_changes", token, args))
            if (page.length() == 0) return pulled
            for (i in 0 until page.length()) {
                val item = page.getJSONObject(i)
                val table = item.getString("entity_type")
                require(table in allowedTables) { "نوع سجل وارد غير مسموح: " + table }
                val remoteId = item.getString("record_id")
                val revision = item.getLong("revision")
                val payload = item.optJSONObject("payload") ?: JSONObject()
                val deleted = !item.isNull("deleted_at")
                db.beginTransaction()
                try {
                    val maxOutbox = db.query("SELECT COALESCE(MAX(id),0) FROM farm_sync_outbox").use { if (it.moveToFirst()) it.getLong(0) else 0L }
                    val mappedState = db.query("SELECT localRecordId,remoteRevision FROM $STATE_TABLE WHERE remoteRecordId=?", arrayOf(remoteId)).use {
                        if (it.moveToFirst()) it.getString(0) to it.getLong(1) else null
                    }
                    var localId = mappedState?.first ?: if (table == "trees") payload.optString("_local_key").takeIf { it.isNotBlank() } else null
                    val localPending = localId != null && db.query(
                        "SELECT 1 FROM farm_sync_outbox WHERE entityType=? AND recordId=? LIMIT 1", arrayOf(table, localId)
                    ).use { it.moveToFirst() }
                    if (localPending) {
                        val knownRevision = mappedState?.second ?: 0L
                        if (knownRevision != revision) {
                            throw IllegalStateException("SYNC_CONFLICT: يوجد تعديل محلي متعارض مع تغيير أحدث من جهاز آخر في سجل " + table + ". احتفظنا بالتعديل المحلي ولم نستبدله.")
                        }
                        saveState(db, table, localId!!, remoteId, revision)
                        cursorTime = item.getString("updated_at")
                        cursorId = remoteId
                        putMeta(db, "cursor_updated_at", cursorTime!!)
                        putMeta(db, "cursor_record_id", cursorId)
                        db.setTransactionSuccessful()
                        pulled++
                        continue
                    }
                    if (deleted) {
                        if (localId != null) db.delete(table, "id=?", arrayOf(localId))
                    } else {
                        val v = values(payload)
                        if (table == "trees") {
                            val treeId = payload.optString("_local_key").ifBlank { localId ?: remoteId }
                            v.put("id", treeId)
                            localId = treeId
                            db.insert(table, SQLiteDatabase.CONFLICT_REPLACE, v)
                        } else if (localId != null) {
                            v.put("id", localId!!.toLong())
                            val updated = db.update(table, SQLiteDatabase.CONFLICT_REPLACE, v, "id=?", arrayOf(localId))
                            if (updated == 0) db.insert(table, SQLiteDatabase.CONFLICT_REPLACE, v)
                        } else {
                            val newId = db.insert(table, SQLiteDatabase.CONFLICT_REPLACE, v)
                            check(newId != -1L) { "تعذر إدراج سجل وارد في " + table }
                            localId = newId.toString()
                        }
                    }
                    if (localId != null) saveState(db, table, localId!!, remoteId, revision)
                    db.delete("farm_sync_outbox", "id>?", arrayOf(maxOutbox.toString()))
                    cursorTime = item.getString("updated_at")
                    cursorId = remoteId
                    putMeta(db, "cursor_updated_at", cursorTime!!)
                    putMeta(db, "cursor_record_id", cursorId)
                    db.setTransactionSuccessful()
                } finally { db.endTransaction() }
                pulled++
            }
            if (page.length() < 500) return pulled
        }
        return pulled
    }

    suspend fun sync(context: Context, database: FarmDatabase, original: SmartFarmSession): Pair<SmartFarmSession, FarmSyncResult> =
        withContext(Dispatchers.IO) {
            check(SupabaseEmailAuth.configured) { "إعداد Supabase غير مكتمل؛ أضف رابط المشروع والمفتاح العام." }
            bindLocalAccount(context, original.email)
            val session = if (original.expiresAt <= System.currentTimeMillis() + 60000L)
                SupabaseEmailAuth.refresh(original) else original
            val user = JSONObject(request("/auth/v1/user", "GET", session.accessToken))
            val userId = user.getString("id")
            val farmId = resolveFarm(session.accessToken, userId)
            val device = deviceId(context)
            registerDevice(session.accessToken, farmId, userId, device)
            val db = database.openHelper.writableDatabase
            ensureLocalTables(db)
            bindLocalDatabase(db, userId, farmId)
            val pulled = pullChanges(db, session.accessToken, farmId)
            val pushed = pushPending(db, session.accessToken, farmId, device)
            val pending = db.query("SELECT COUNT(*) FROM farm_sync_outbox").use { if (it.moveToFirst()) it.getInt(0) else 0 }
            session to FarmSyncResult(pushed, pulled, pending, farmId)
        }
}