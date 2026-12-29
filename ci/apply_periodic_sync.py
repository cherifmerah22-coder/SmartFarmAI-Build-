#!/usr/bin/env python3
"""Install network-constrained periodic sync for authenticated offline-first farm data."""
from pathlib import Path

root = Path("SmartFarmAI/app/src/main/java/com/smartfarm/ai")
account = root / "AccountAuth.kt"
worker = root / "FarmPeriodicSyncWorker.kt"
if not account.is_file():
    raise SystemExit("AccountAuth.kt is missing")

worker_source = r'''package com.smartfarm.ai

import android.content.Context
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import com.smartfarm.ai.data.FarmDatabase
import java.util.concurrent.TimeUnit

class FarmPeriodicSyncWorker(
    appContext: Context,
    params: WorkerParameters
) : CoroutineWorker(appContext, params) {
    override suspend fun doWork(): Result {
        val session = SecureSessionStore.load(applicationContext) ?: return Result.success()
        if (!SupabaseEmailAuth.configured) return Result.success()
        return try {
            val (renewed, _) = FarmSyncEngine.sync(
                applicationContext,
                FarmDatabase.get(applicationContext),
                session
            )
            if (renewed.accessToken != session.accessToken ||
                renewed.refreshToken != session.refreshToken ||
                renewed.expiresAt != session.expiresAt) {
                SecureSessionStore.save(applicationContext, renewed)
            }
            Result.success()
        } catch (_: Exception) {
            Result.retry()
        }
    }
}

object FarmSyncScheduler {
    private const val UNIQUE_WORK = "smartfarmai-periodic-farm-sync"

    fun schedule(context: Context) {
        val constraints = Constraints.Builder()
            .setRequiredNetworkType(NetworkType.CONNECTED)
            .build()
        val request = PeriodicWorkRequestBuilder<FarmPeriodicSyncWorker>(15, TimeUnit.MINUTES)
            .setConstraints(constraints)
            .setBackoffCriteria(androidx.work.BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS)
            .build()
        WorkManager.getInstance(context.applicationContext).enqueueUniquePeriodicWork(
            UNIQUE_WORK,
            ExistingPeriodicWorkPolicy.KEEP,
            request
        )
    }

    fun cancel(context: Context) {
        WorkManager.getInstance(context.applicationContext).cancelUniqueWork(UNIQUE_WORK)
    }
}
'''
worker.write_text(worker_source, encoding="utf-8")

s = account.read_text(encoding="utf-8")
if "import androidx.work.WorkManager" not in s:
    s = s.replace("import androidx.compose.runtime.LaunchedEffect", "import androidx.compose.runtime.LaunchedEffect\nimport androidx.work.WorkManager", 1)
# Schedule only for a signed-in, configured account; WorkManager itself waits for network.
needle = '''    LaunchedEffect(Unit) {
        val current=session'''
replacement = '''    LaunchedEffect(session?.accessToken, SupabaseEmailAuth.configured) {
        if (session != null && SupabaseEmailAuth.configured) {
            FarmSyncScheduler.schedule(context)
        } else {
            FarmSyncScheduler.cancel(context)
        }
    }
    LaunchedEffect(Unit) {
        val current=session'''
if "FarmSyncScheduler.schedule(context)" not in s:
    if needle not in s:
        raise SystemExit("Could not locate AccountScreen session initialization")
    s = s.replace(needle, replacement, 1)
logout = '''                    SecureSessionStore.clear(context);session=null;refreshFailed=false'''
if "FarmSyncScheduler.cancel(context)" not in s:
    if logout not in s:
        raise SystemExit("Could not locate account logout cleanup")
    s = s.replace(logout, '''                    FarmSyncScheduler.cancel(context)
                    SecureSessionStore.clear(context);session=null;refreshFailed=false''', 1)
account.write_text(s, encoding="utf-8")

if "PeriodicWorkRequestBuilder<FarmPeriodicSyncWorker>" not in worker.read_text(encoding="utf-8"):
    raise SystemExit("Periodic WorkManager worker verification failed")
if "FarmSyncScheduler.schedule(context)" not in account.read_text(encoding="utf-8"):
    raise SystemExit("Periodic sync is not scheduled from the authenticated account")
print("Network-constrained 15-minute periodic sync worker installed; session is read from encrypted Android Keystore storage; logout cancels scheduled sync.")
