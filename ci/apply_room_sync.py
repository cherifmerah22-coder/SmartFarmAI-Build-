#!/usr/bin/env python3
"""Add a durable, offline-first Room change journal without altering farm records."""
from pathlib import Path
import re
root=Path("SmartFarmAI/app/src/main/java/com/smartfarm/ai/data")
db=root/"FarmDatabase.kt"; dao=root/"FarmDao.kt"; models=root/"Models.kt"
for p in (db,dao,models):
    if not p.is_file(): raise SystemExit("Missing Room source: "+str(p))
d=db.read_text(encoding="utf-8"); a=dao.read_text(encoding="utf-8"); m=models.read_text(encoding="utf-8")
if "data class FarmSyncOutboxEntity" not in m:
    m += """

@Entity(tableName = "farm_sync_outbox", indices = [androidx.room.Index(value = ["entityType", "recordId"]), androidx.room.Index(value = ["mutationId"], unique = true)])
data class FarmSyncOutboxEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val entityType: String,
    val recordId: String,
    val operation: String,
    val mutationId: String,
    val createdAt: Long = System.currentTimeMillis()
)
"""
    models.write_text(m,encoding="utf-8")
if "FarmSyncOutboxEntity::class" not in d:
    d,n=re.subn(r'@Database\(entities = \[(.*?)\], version = 8, exportSchema = false\)',
        lambda x: '@Database(entities = ['+x.group(1)+', FarmSyncOutboxEntity::class], version = 9, exportSchema = false)',
        d,count=1,flags=re.S)
    if n!=1: raise SystemExit("Could not add Room outbox entity to schema 9")
    marker="        @Volatile private var INSTANCE: FarmDatabase? = null"
    migration="""
        // Durable offline change journal. Existing farm tables and records are untouched.
        private val MIGRATION_8_9 = object : Migration(8, 9) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL("CREATE TABLE IF NOT EXISTS farm_sync_outbox (id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL, entityType TEXT NOT NULL, recordId TEXT NOT NULL, operation TEXT NOT NULL, mutationId TEXT NOT NULL, createdAt INTEGER NOT NULL)")
                db.execSQL("CREATE INDEX IF NOT EXISTS index_farm_sync_outbox_entityType_recordId ON farm_sync_outbox(entityType, recordId)")
                db.execSQL("CREATE UNIQUE INDEX IF NOT EXISTS index_farm_sync_outbox_mutationId ON farm_sync_outbox(mutationId)")
                val tracked = listOf("trees", "issues", "irrigation_logs", "poultry_records", "water_readings", "electrical_readings", "dog_records", "finance_records", "inventory_items", "tree_observations", "farm_tasks")
                tracked.forEach { table ->
                    // A recovered app schema may not contain every optional farm module table.
                    // Guard each trigger group so a missing optional table cannot abort the 8->9 migration.
                    val tableExists = db.query("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", arrayOf(table)).use { it.moveToFirst() }
                    if (tableExists) {
                        db.execSQL("CREATE TRIGGER IF NOT EXISTS sync_"+table+"_insert AFTER INSERT ON "+table+" BEGIN INSERT INTO farm_sync_outbox(entityType,recordId,operation,mutationId,createdAt) VALUES('"+table+"',CAST(NEW.id AS TEXT),'UPSERT',lower(hex(randomblob(4)))||'-'||lower(hex(randomblob(2)))||'-4'||substr(lower(hex(randomblob(2))),2)||'-a'||substr(lower(hex(randomblob(2))),2)||'-'||lower(hex(randomblob(6))),CAST(strftime('%s','now') AS INTEGER)*1000); END")
                        db.execSQL("CREATE TRIGGER IF NOT EXISTS sync_"+table+"_update AFTER UPDATE ON "+table+" BEGIN INSERT INTO farm_sync_outbox(entityType,recordId,operation,mutationId,createdAt) VALUES('"+table+"',CAST(NEW.id AS TEXT),'UPSERT',lower(hex(randomblob(4)))||'-'||lower(hex(randomblob(2)))||'-4'||substr(lower(hex(randomblob(2))),2)||'-a'||substr(lower(hex(randomblob(2))),2)||'-'||lower(hex(randomblob(6))),CAST(strftime('%s','now') AS INTEGER)*1000); END")
                        db.execSQL("CREATE TRIGGER IF NOT EXISTS sync_"+table+"_delete AFTER DELETE ON "+table+" BEGIN INSERT INTO farm_sync_outbox(entityType,recordId,operation,mutationId,createdAt) VALUES('"+table+"',CAST(OLD.id AS TEXT),'DELETE',lower(hex(randomblob(4)))||'-'||lower(hex(randomblob(2)))||'-4'||substr(lower(hex(randomblob(2))),2)||'-a'||substr(lower(hex(randomblob(2))),2)||'-'||lower(hex(randomblob(6))),CAST(strftime('%s','now') AS INTEGER)*1000); END")
                    }
                }
            }
        }
"""
    if marker not in d: raise SystemExit("Could not find Room database initialization marker")
    d=d.replace(marker,migration+"\n"+marker,1)
    chain=".addMigrations(MIGRATION_1_2, MIGRATION_2_3, MIGRATION_3_4, MIGRATION_4_5, MIGRATION_5_6, MIGRATION_6_7, MIGRATION_7_8)"
    if chain not in d: raise SystemExit("Could not locate Room 4-to-8 migration chain")
    d=d.replace(chain,chain[:-1]+", MIGRATION_8_9)",1)
    db.write_text(d,encoding="utf-8")
if "fun pendingSyncChanges" not in a:
    insert="""
    @Insert
    suspend fun addSyncOutboxChange(change: FarmSyncOutboxEntity): Long
    @Query("SELECT * FROM farm_sync_outbox ORDER BY id LIMIT :limit")
    suspend fun pendingSyncChanges(limit: Int = 200): List<FarmSyncOutboxEntity>
    @Query("DELETE FROM farm_sync_outbox WHERE id IN (:ids)")
    suspend fun acknowledgeSyncChanges(ids: List<Long>)
    @Query("SELECT COUNT(*) FROM farm_sync_outbox")
    suspend fun pendingSyncChangeCount(): Int
"""
    pos=a.rfind("}")
    if pos<0: raise SystemExit("FarmDao interface closing brace not found")
    a=a[:pos]+insert+a[pos:]; dao.write_text(a,encoding="utf-8")
dbs=db.read_text(encoding="utf-8")
if "version = 9" not in dbs or "MIGRATION_8_9" not in dbs or "FarmSyncOutboxEntity::class" not in dbs: raise SystemExit("Room outbox schema integration incomplete")
if "tree_observations" not in dbs or "farm_tasks" not in dbs or "_insert AFTER INSERT" not in dbs or "_update AFTER UPDATE" not in dbs or "_delete AFTER DELETE" not in dbs: raise SystemExit("Not all farm tables have write/delete journal triggers")
if "pendingSyncChanges" not in dao.read_text(encoding="utf-8"): raise SystemExit("Outbox DAO methods missing")
print("Room schema 9 offline change journal installed; trigger creation is guarded for optional tables; existing farm rows are preserved.")
