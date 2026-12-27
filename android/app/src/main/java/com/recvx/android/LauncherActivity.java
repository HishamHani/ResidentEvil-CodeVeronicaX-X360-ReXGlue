package com.recvx.android;

import android.app.Activity;
import android.content.Intent;
import android.database.Cursor;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.provider.DocumentsContract;
import android.view.Gravity;
import android.view.View;
import android.graphics.Typeface;
import android.widget.*;
import java.io.*;
import java.security.MessageDigest;
import java.util.Locale;

public final class LauncherActivity extends Activity {
    private static final int PICK = 10, PICK_DRIVER = 11, PICK_DIRECT = 12, PICK_MODULE = 13;
    private TextView moduleStatus;
    private TextView testResults;
    private Button installedModule, selectModule;
    private boolean builtInModule() {
        return new File(getApplicationInfo().nativeLibraryDir, "librecvx.so").isFile();
    }
    private boolean moduleReady() {
        return builtInModule() || LocalModule.ready(getNoBackupFilesDir());
    }
    private void linkModule(Uri selected) {
        if (busy) return;
        busy = true;
        refresh();
        moduleStatus.setText("Verifying the previous APK on this device…");
        new Thread(() -> {
            String problem = null;
            try (InputStream in = selected == null
                    ? new FileInputStream(getPackageManager().getApplicationInfo(
                        LocalModule.PREVIOUS_PACKAGE, 0).sourceDir)
                    : getContentResolver().openInputStream(selected)) {
                LocalModule.install(in, getNoBackupFilesDir());
            } catch (android.content.pm.PackageManager.NameNotFoundException e) {
                problem = "Previous app not found. Choose your 0.3.4.x APK or build ZIP.";
            } catch (Exception e) {
                problem = "Could not link this build. " + e.getMessage();
            }
            final String report = problem;
            runOnUiThread(() -> {
                if (isDestroyed()) return;
                busy = false;
                refresh();
                if (report != null) moduleStatus.setText(report);
                else Toast.makeText(this, "Verified game module ready", Toast.LENGTH_SHORT).show();
            });
        }, "VerifyPreviousBuild").start();
    }
    private TextView driverStatus;
    private CheckBox customDriver;
    private Button installDriver;
    private static final String EXPECTED = "c552c6995462a5cefdd52c07bebd28fff4481164b19a445c636d7b54736f3c70";
    private TextView status;
    private Button play, choose, direct, local;
    private boolean busy;
    private File game() { return new File(getFilesDir(), "game"); }

    private LinearLayout page(){
        LinearLayout p=new LinearLayout(this);p.setOrientation(LinearLayout.VERTICAL);p.setPadding(dp(18),dp(16),dp(18),dp(28));return p;
    }
    private LinearLayout group(LinearLayout parent,String label){
        LinearLayout section=new LinearLayout(this);section.setOrientation(LinearLayout.VERTICAL);section.setPadding(dp(14),dp(12),dp(14),dp(8));section.setBackground(RecvxUi.round(this,RecvxUi.PANEL,16,RecvxUi.BORDER));parent.addView(section);
        TextView h=new TextView(this);h.setText(label);h.setTextSize(14);h.setTypeface(null,Typeface.BOLD);h.setTextColor(RecvxUi.ACCENT);section.addView(h);return section;
    }
    private void heading(LinearLayout p,String label,String detail){
        TextView h=new TextView(this);h.setText(label);h.setTextSize(24);h.setTypeface(null,Typeface.BOLD);h.setTextColor(RecvxUi.TEXT);p.addView(h);
        TextView d=new TextView(this);d.setText(detail);d.setTextSize(13);d.setTextColor(RecvxUi.MUTED);d.setPadding(0,dp(4),0,dp(16));p.addView(d);
    }
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        // New package installs have their own preferences. Never rewrite legacy settings.
        // Apply the new shader-test default once to existing installs too.
        // Do not override later manual changes or unrelated saved settings.
        android.content.SharedPreferences perfDefaults=getSharedPreferences("perf",0);
        if(!perfDefaults.getBoolean("spirv_layout_profile_v32_applied",false)){
            perfDefaults.edit().putBoolean("spirv_opt",true)
                .putBoolean("spirv_layout_profile_v32_applied",true).apply();
        }
        if (!perfDefaults.contains("mode")) {
            perfDefaults.edit().putInt("mode", 26).putBoolean("pm4_bulk", true)
                .putBoolean("native_rt_fast", true).putBoolean("skip_same_constants", true)
                .putBoolean("async_shaders", false).putBoolean("record_split_2048", false)
                .putBoolean("async_record", false).apply();
        }
        LinearLayout root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);root.setBackgroundColor(RecvxUi.BG);
        // Target SDK 35 draws edge to edge. Keep every navigation button
        // reachable with either gesture or three-button system navigation.
        if (android.os.Build.VERSION.SDK_INT >= 35) {
            root.setOnApplyWindowInsetsListener((view, windowInsets) -> {
                android.graphics.Insets safe = windowInsets.getInsets(
                    android.view.WindowInsets.Type.systemBars() |
                    android.view.WindowInsets.Type.displayCutout());
                view.setPadding(safe.left, safe.top, safe.right, safe.bottom);
                return windowInsets;
            });
        }
        TextView brand=new TextView(this);brand.setText("RECVX  /  PERFORMANCE");brand.setTextColor(RecvxUi.ACCENT);brand.setTextSize(15);brand.setTypeface(null,Typeface.BOLD);brand.setPadding(dp(20),dp(18),dp(20),dp(12));root.addView(brand);
        LinearLayout home=page(), graphics=page(), performance=page(), controls=page(), diagnostics=page();
        LinearLayout column=home;
        heading(home,"Game library","Native ARM64  /  Vulkan  /  0.4.0 RC1");
        TextView title = new TextView(this);
        title.setText("RESIDENT EVIL\nCODE: Veronica X");
        title.setTextColor(RecvxUi.ACCENT); title.setTextSize(28);title.setTypeface(null,Typeface.BOLD);
        title.setPadding(dp(20),dp(28),dp(20),dp(28));title.setBackground(RecvxUi.round(this,RecvxUi.PANEL,20,RecvxUi.BORDER));
        column.addView(title);
        if (!builtInModule()) {
            LinearLayout setup = group(home, "1  /  Link a previous build");
            moduleStatus = new TextView(this);
            setup.addView(moduleStatus);
            installedModule = new Button(this);
            installedModule.setText("Use installed 0.3.4.x");
            installedModule.setOnClickListener(v -> linkModule(null));
            setup.addView(installedModule);
            selectModule = new Button(this);
            selectModule.setText("Choose previous APK or ZIP");
            selectModule.setOnClickListener(v -> {
                if (!busy) startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT)
                    .addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION), PICK_MODULE);
            });
            setup.addView(selectModule);
            heading(home, "2  /  Game data", "Select your folder containing Default.xex and BHCV.");
        }
        status = new TextView(this);
        status.setTextColor(0xffdddddd); status.setPadding(0,dp(16),0,dp(16));
        column.addView(status);
        choose = new Button(this); choose.setText("Import extracted game folder");
        choose.setOnClickListener(v -> {
            if (!busy) startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION), PICK);
        });
        column.addView(choose);
        direct=new Button(this);direct.setText("Use existing game folder (no copy)");
        direct.setOnClickListener(v->{
            if(busy)return;
            if(android.os.Build.VERSION.SDK_INT<30){
                Toast.makeText(this,"Direct mode requires Android 11 or newer; use Import.",Toast.LENGTH_LONG).show();return;
            }
            if(!android.os.Environment.isExternalStorageManager()){
                new android.app.AlertDialog.Builder(this).setTitle("Optional direct folder access")
                    .setMessage("Android requires broad All files access for the native engine to open existing game files by path. This is optional: Import works without it. If granted, select your game folder again here. Access can be revoked in Settings.")
                    .setNegativeButton("Cancel",null).setPositiveButton("Open Android settings",(dialog,which)->{
                        try{startActivity(new Intent(android.provider.Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                            Uri.parse("package:"+getPackageName())));}
                        catch(Exception e){Toast.makeText(this,"Permission settings unavailable; use Import.",Toast.LENGTH_LONG).show();}
                    }).show();
                return;
            }
            startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE),PICK_DIRECT);
        });
        column.addView(direct);
        local=new Button(this);local.setText("Use imported copy instead");
        local.setOnClickListener(v->{getSharedPreferences("storage",0).edit().remove("direct_path").apply();refresh();});
        column.addView(local);
        column=graphics;heading(graphics,"Graphics","Vulkan driver and power management");
        column=group(graphics,"Driver & GPU power");
        TextView driverTitle=new TextView(this);driverTitle.setText("GPU driver (Vulkan)");driverTitle.setTextColor(RecvxUi.ACCENT);column.addView(driverTitle);
        driverStatus=new TextView(this);driverStatus.setTextColor(0xffdddddd);column.addView(driverStatus);
        customDriver=new CheckBox(this);customDriver.setText("Use installed custom driver instead of system Qualcomm");
        customDriver.setChecked(getSharedPreferences("driver",0).getBoolean("enabled",false));
        customDriver.setOnCheckedChangeListener((b,checked)->getSharedPreferences("driver",0).edit().putBoolean("enabled",checked).apply());
        column.addView(customDriver);
        CheckBox turbo=option(column,"gpu_turbo","Force Max GPU Clocks (experimental)",false);
        turbo.setEnabled(android.os.Build.VERSION.SDK_INT>=29);
        final int[] turboIntervals={0,5,10,15,30};
        Spinner turboReassert=choice(column,"gpu_turbo_reassert_index","Request maximum GPU clocks again every",new String[]{"0 s (initial / resume only)","5 s (recommended)","10 s","15 s","30 s"},1);
        turboReassert.setEnabled(android.os.Build.VERSION.SDK_INT>=29 && turbo.isChecked());
        turbo.setOnCheckedChangeListener((button,checked)->{
            getSharedPreferences("perf",0).edit().putBoolean("gpu_turbo",checked).apply();
            turboReassert.setEnabled(android.os.Build.VERSION.SDK_INT>=29 && checked);
        });
        TextView turboNote=new TextView(this);
        turboNote.setText("AdrenoTools max-clock request for system or Turnip driver. Foreground only; releases on focus loss or thermal warning. Periodic reassert applies only with Turbo enabled. Higher heat and battery use. Android thermal protection remains active.");
        turboNote.setTextColor(0xffbcbcbc);column.addView(turboNote);
        installDriver=new Button(this);installDriver.setText("Install custom Vulkan driver ZIP");
        installDriver.setOnClickListener(v->{
            if(busy)return;
            new android.app.AlertDialog.Builder(this).setTitle("Install native GPU driver?")
              .setMessage("Only import a driver ZIP from a trusted source. It contains executable native code. Installation is private to RECVX; it does not change Android's system driver.")
              .setNegativeButton("Cancel",null).setPositiveButton("Choose ZIP",(a,b)->{
                Intent pick=new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("*/*").addCategory(Intent.CATEGORY_OPENABLE);
                startActivityForResult(pick,PICK_DRIVER);
              }).show();
        });column.addView(installDriver);
        play = new Button(this); play.setText("PLAY  •  Resident Evil");
        column=performance;heading(performance,"Performance","Choose a profile. Changes apply on the next launch.");
        LinearLayout presets=group(performance,"Performance profiles");
        column=group(performance,"Frame pacing & monitoring");
        TextView modeLabel=new TextView(this); modeLabel.setText("Performance test mode"); column.addView(modeLabel);
        Spinner mode=new Spinner(this);
        String[] modes={"Standard (optimized CPU)", "Short GPU polling", "Short polling + batched submission",
            "Mobile split (128 draws)", "Mobile split (512 draws)", "Skip page refresh (experimental)",
            "Adreno balanced (recommended test)", "Two shader workers only",
            "Direct fence polling only", "Deferred submission + 1024 draws",
            "Adreno index reuse (legacy)", "Index reuse + 256 draws", "Index reuse + 4096 draws",
            "Adreno large batches (recommended)", "Deferred frame (no forced splits)",
            "Large batches + 4 shader workers", "Large batches + legacy render passes",
            "Constant reuse + large batches", "Constant reuse + 1024 draws",
            "Texture + constant reuse (recommended)", "Texture + constant reuse + 1024 draws",
            "Mobile Native (1300 draws)", "Mobile Native (no forced splits)",
            "Mobile Native (1024 draws)", "Mobile Native (4096 draws)",
            "Native + texture / constant reuse", "Target 30 FPS • adaptive Vulkan"};
        mode.setAdapter(new ArrayAdapter<String>(this, android.R.layout.simple_spinner_dropdown_item, modes));
        mode.setSelection(Math.min(modes.length-1, Math.max(0, getSharedPreferences("perf",0).getInt("mode",26))));
        column.addView(mode);
        CheckBox showFps=new CheckBox(this);
        showFps.setText("Show internal FPS overlay");
        showFps.setChecked(getSharedPreferences("perf",0).getBoolean("show_fps",true));
        column.addView(showFps);
        CheckBox profileDraws=new CheckBox(this);
        profileDraws.setText("Detailed draw timing (diagnostic; may reduce FPS)");
        profileDraws.setChecked(getSharedPreferences("perf",0).getBoolean("profile_draws",false));
        column.addView(profileDraws);
        CheckBox gpuTimestamps=option(column,"gpu_timestamps","GPU timestamps (diagnostic, disables streaming)",false);
        Button advanced=new Button(this);advanced.setText("Show advanced engine settings");performance.addView(advanced);
        LinearLayout advancedBody=new LinearLayout(this);advancedBody.setOrientation(LinearLayout.VERTICAL);advancedBody.setVisibility(View.GONE);performance.addView(advancedBody);
        advanced.setOnClickListener(v->{boolean open=advancedBody.getVisibility()!=View.VISIBLE;advancedBody.setVisibility(open?View.VISIBLE:View.GONE);advanced.setText(open?"Hide advanced engine settings":"Show advanced engine settings");});
        column=group(advancedBody,"CPU scheduling & shader cache");
        CheckBox adpf=option(column,"adpf","Android performance hint (native ADPF, Android 13+)",true);
        CheckBox idle=option(column,"adaptive_idle","Adaptive GPU command idle wait",true);
        CheckBox affinity=option(column,"gpu_affinity","Prefer fast CPU cluster when Prime is off (experimental)",false);
        CheckBox prime=option(column,"gpu_prime_core","Prefer Prime core for GPU commands (OS may override)",true);
        CheckBox roleSched=option(column,"role_sched","Topology-aware main, presenter and recording thread placement",true);
        CheckBox async=option(column,"async_shaders","Asynchronous shader compilation (may omit cold draws)",true);
        CheckBox cache=option(column,"shader_cache","Store and precompile previously seen shaders at startup",true);
        CheckBox nativeCache=option(column,"native_pipeline_cache","Persistent native Vulkan pipeline cache (driver-specific)",true);
        column=group(advancedBody,"Descriptor & raster optimizations");
        CheckBox uniformCache=option(column,"immutable_uniform_cache","Immutable uniform / descriptor reuse (experimental)",false);
        CheckBox pm4Bulk=option(column,"pm4_bulk","PM4 contiguous constant packets fastpath",false);
        CheckBox primitiveFast=option(column,"primitive_fast","Native auto-indexed primitive fastpath",false);
        CheckBox rtFast=option(column,"native_rt_fast","Skip empty render-target transfers",false);
        CheckBox resolveLegacy=option(column,"resolve_legacy_dump","Bypass redundant resolve preflight",false);
        CheckBox spirvOpt=option(column,"spirv_opt","SPIR-V optimization (experimental; validate image)",true);
        CheckBox shaderDisk=option(column,"spirv_persistent","Persistent validated optimized shader cache",true);
        CheckBox shaderAdvanced=option(column,"spirv_advanced","Additional SPIR-V optimization passes (experimental)",false);
        CheckBox tripleStaging=option(column,"triple_staging","Triple-buffered mapped GPU staging (experimental)",true);
        CheckBox workerHint=option(column,"multi_adpf","ADPF for Vulkan recording worker",true);
        CheckBox affinityAudit=option(column,"affinity_audit","Audit and restore permitted Prime Core affinity",true);
        CheckBox foldClear=option(column,"fold_clear","Merge adjacent full color clear into render loadOp",true);
        column=group(advancedBody,"Storage, audio & diagnostics");
        CheckBox ioOffsets=option(column,"io_offsets","Title I/O: explicit offset and scatter read fixes",true);
        CheckBox ioHistory=option(column,"io_history","Keep recent file reads for Disc Read Error reports",true);
        CheckBox aliasRecovery=option(column,"io_alias_recovery","Experimental physical alias recovery (only for committed writable backing)",false);
        CheckBox audioShortLock=option(column,"audio_short_lock","Audio: shorter callback queue lock",true);
        CheckBox audioProfile=option(column,"audio_profile","Guest audio callback CPU timing (diagnostic)",false);
        CheckBox presentProfile=option(column,"present_profile","SDL paint CPU timing (diagnostic)",false);
        CheckBox threadProfile=option(column,"thread_profile","Process thread CPU profiling (diagnostic)",false);
        column=group(advancedBody,"Native rendering & command recording");
        CheckBox nativeRenderer=option(column,"native_renderer","Specialized renderer: exact pipeline dispatch (preview)",true);
        CheckBox material=option(column,"native_material","Specialized sampler/material cache",true);
        CheckBox materialVerify=option(column,"native_material_verify","Verify material cache (diagnostic)",false);
        CheckBox nativeVerify=option(column,"native_renderer_verify","Verify native pipeline state against original (diagnostic)",false);
        CheckBox dynamicUbo=option(column,"dynamic_ubo","Dynamic uniform descriptors (Turnip only; ignored on Qualcomm stock)",true);
        CheckBox disableToasts=option(column,"disable_desktop_toasts","Suppress desktop achievement popups (reduce repeated presentation)",true);
        CheckBox streamRecord=option(column,"stream_record","Fixed 256 KiB streaming for other modes",false);
        CheckBox tileGuard=option(column,"tile_split_guard","Preserve active render pass at optional splits (experimental)",false);
        CheckBox parallelRecord=option(column,"async_record","Parallel Vulkan recording + submit (midframe preview)",true);
        CheckBox adaptiveRecord=option(column,"async_record_adaptive","Adaptive recording (reduce stalls; experimental)",true);
        CheckBox splitRecord=option(column,"record_split_2048","2048-draw split for parallel A/B test",true);
        CheckBox submitWorker=option(column,"async_submit_worker","Async midframe queue submission (experimental)",false);
        CheckBox directUpload=option(column,"direct_upload","Direct coherent upload (guarded, may use 512 MB dense buffer)",false);
        CheckBox cpuFast=option(column,"cpu_constant_fastpath","ARM64 CPU constant fast path (NEON + float packing)",true);
        CheckBox skipSame=option(column,"skip_same_constants","Skip redundant float / bool constant copies (experimental A/B)",false);
        column=group(advancedBody,"Memory & presentation");
        Spinner preloadWorkers=choice(column,"preload_workers","Startup precompile workers",new String[]{"4 workers (recommended)","2 workers","6 workers","Use gameplay worker count","5 workers"},0);
        CheckBox fifo=option(column,"fifo_present","Prefer FIFO presentation (no immediate/mailbox)",false);
        CheckBox geometry=option(column,"avoid_geometry","Prefer vertex shader expansion / triangle lists (experimental)",false);
        CheckBox sparse=option(column,"sparse_memory","Vulkan sparse shared memory (if supported)",true);
        CheckBox dense=option(column,"dense_host","Dense coherent shared memory (512 MB, experimental)",false);
        CheckBox rtCache=option(column,"rt_cache","Persistent render-target pipeline cache",true);
        Spinner resolve=choice(column,"resolve_readback","Resolve readback",new String[]{"SDK default (none)","Fast Readbacks (fence-aware delayed staging)","Full synchronous staging","Coherent UMA (experimental; full staging fallback)"},0);
        CheckBox memexportEnabled=option(column,"memexport_enabled","CPU memexport readback (disable only for compatibility testing)",true);
        CheckBox pageRefresh=option(column,"page_refresh","Refresh GPU-written page state (recommended for correctness)",true);
        Button reference=new Button(this);reference.setText("XenDroid reference profile (experimental)");
        column.addView(reference);
        CheckBox quickPoll=option(column,"short_poll","Short guest GPU-register waits (experimental)",false);
        CheckBox memexport=option(column,"fast_memexport","Fast double-buffered memory export (with fallback)",true);
        CheckBox depth=option(column,"depth_float24","Convert float24 depth in pixel shader (compatibility)",false);
        Spinner workers=choice(column,"workers","Pipeline worker count",new String[]{"Preset default","Automatic","2 workers","4 workers","5 workers"},0);
        Spinner budget=choice(column,"texture_budget","Texture cache budget (soft / hard)",new String[]{"384 / 768 MB (default)","512 / 1024 MB","768 / 1536 MB"},0);
        Spinner aniso=choice(column,"anisotropy","Anisotropic filtering",new String[]{"SDK default (4x eligible textures)","Original guest filtering (no override)","Disable anisotropy (lower quality)"},0);
        Button recommended=new Button(this);recommended.setText("Balanced • restore recommended");
        presets.addView(recommended);
        Runnable restoreBase=()->{
            mode.setSelection(25);
            streamRecord.setChecked(false);tileGuard.setChecked(false);
            parallelRecord.setChecked(true);adaptiveRecord.setChecked(true);splitRecord.setChecked(true);
            nativeRenderer.setChecked(true);material.setChecked(true);dynamicUbo.setChecked(true);
            prime.setChecked(true);cpuFast.setChecked(true);affinity.setChecked(false);roleSched.setChecked(true);
            submitWorker.setChecked(false);spirvOpt.setChecked(true);
            shaderDisk.setChecked(true);shaderAdvanced.setChecked(false);tripleStaging.setChecked(true);
            workerHint.setChecked(true);affinityAudit.setChecked(true);foldClear.setChecked(true);
            ioOffsets.setChecked(true);ioHistory.setChecked(true);audioShortLock.setChecked(true);aliasRecovery.setChecked(false);
            audioProfile.setChecked(false);presentProfile.setChecked(false);
            directUpload.setChecked(false);dense.setChecked(false);resolve.setSelection(0);
            nativeVerify.setChecked(false);materialVerify.setChecked(false);
            profileDraws.setChecked(false);gpuTimestamps.setChecked(false);threadProfile.setChecked(false);
            pm4Bulk.setChecked(false);primitiveFast.setChecked(false);rtFast.setChecked(false);
            resolveLegacy.setChecked(false);uniformCache.setChecked(false);skipSame.setChecked(false);
            adpf.setChecked(true);idle.setChecked(true);async.setChecked(true);cache.setChecked(true);
            nativeCache.setChecked(true);rtCache.setChecked(true);disableToasts.setChecked(true);
            workers.setSelection(0);preloadWorkers.setSelection(0);
            fifo.setChecked(false);geometry.setChecked(false);sparse.setChecked(true);
            quickPoll.setChecked(false);memexport.setChecked(true);memexportEnabled.setChecked(true);
            pageRefresh.setChecked(true);depth.setChecked(false);budget.setSelection(0);aniso.setSelection(0);
            getSharedPreferences("perf",0).edit().putInt("mode",25).putBoolean("profile_draws",false).apply();
        };
        recommended.setOnClickListener(v -> {
            restoreBase.run();
            Toast.makeText(this,"Balanced restored. Driver and GPU clocks unchanged.",Toast.LENGTH_SHORT).show();
        });
        Button target = new Button(this);
        target.setText("Target 30 FPS • adaptive Vulkan");
        presets.addView(target, 1);
        target.setOnClickListener(v -> {
            restoreBase.run();
            mode.setSelection(26);
            splitRecord.setChecked(false);
            parallelRecord.setChecked(false);
            pm4Bulk.setChecked(true);
            rtFast.setChecked(true);
            skipSame.setChecked(true);
            async.setChecked(false);
            getSharedPreferences("perf",0).edit().putInt("mode",26).apply();
            Toast.makeText(this, "Adaptive recording selected for next launch.", Toast.LENGTH_SHORT).show();
        });
        Button heavy=new Button(this);heavy.setText("CPU-heavy • performance preview");presets.addView(heavy);
        heavy.setOnClickListener(v->{restoreBase.run();mode.setSelection(23);splitRecord.setChecked(false);skipSame.setChecked(true);cpuFast.setChecked(true);uniformCache.setChecked(true);dynamicUbo.setChecked(false);parallelRecord.setChecked(true);adaptiveRecord.setChecked(true);getSharedPreferences("perf",0).edit().putInt("mode",23).apply();Toast.makeText(this,"CPU-heavy preview: 1024-draw splits and static uniform reuse. Restore Balanced if slower or incorrect.",Toast.LENGTH_LONG).show();});
        TextView profileNote=new TextView(this);profileNote.setText("Target 30 FPS is the default. It adapts recording to scene load. Compare with Balanced after shaders warm up. The actual frame rate depends on the device.");presets.addView(profileNote);
        Button noSplits=new Button(this);noSplits.setText("A/B: no forced midframe splits (mode 22)");column.addView(noSplits);
        noSplits.setOnClickListener(v->{
            mode.setSelection(22);splitRecord.setChecked(false);
            Toast.makeText(this,"Only split threshold changed. Existing driver and advanced options preserved.",Toast.LENGTH_SHORT).show();
        });
        Button largeSplits=new Button(this);largeSplits.setText("A/B: 4096-draw splits (mode 24)");column.addView(largeSplits);
        largeSplits.setOnClickListener(v->{
            mode.setSelection(24);splitRecord.setChecked(false);
            Toast.makeText(this,"Split threshold changed to 4096. Other advanced options preserved.",Toast.LENGTH_SHORT).show();
        });
        Button staticUniforms=new Button(this);staticUniforms.setText("A/B: immutable uniform cache (static descriptors)");column.addView(staticUniforms);
        staticUniforms.setOnClickListener(v->{
            dynamicUbo.setChecked(false);uniformCache.setChecked(true);
            Toast.makeText(this,"Static uniform reuse enabled; compare same scene and driver after restart.",Toast.LENGTH_SHORT).show();
        });
        reference.setOnClickListener(v->{
            mode.setSelection(21);adpf.setChecked(true);idle.setChecked(true);
            shaderDisk.setChecked(false);shaderAdvanced.setChecked(false);tripleStaging.setChecked(false);
            workerHint.setChecked(false);affinityAudit.setChecked(false);foldClear.setChecked(false);
            ioOffsets.setChecked(false);ioHistory.setChecked(true);audioShortLock.setChecked(false);aliasRecovery.setChecked(false);roleSched.setChecked(false);
            audioProfile.setChecked(false);presentProfile.setChecked(false);
            affinity.setChecked(false);prime.setChecked(false);async.setChecked(true);cache.setChecked(true);
            nativeCache.setChecked(true);rtCache.setChecked(true);workers.setSelection(4);
            preloadWorkers.setSelection(4);fifo.setChecked(true);geometry.setChecked(true);
            sparse.setChecked(false);dense.setChecked(true);resolve.setSelection(1);memexport.setChecked(true);
            budget.setSelection(0);pageRefresh.setChecked(true);memexportEnabled.setChecked(true);aniso.setSelection(1);
            uniformCache.setChecked(false);skipSame.setChecked(false);cpuFast.setChecked(false);submitWorker.setChecked(false);directUpload.setChecked(false);streamRecord.setChecked(false);tileGuard.setChecked(false);parallelRecord.setChecked(false);splitRecord.setChecked(false);pm4Bulk.setChecked(false);primitiveFast.setChecked(false);rtFast.setChecked(false);resolveLegacy.setChecked(false);spirvOpt.setChecked(false);threadProfile.setChecked(false);nativeRenderer.setChecked(true);nativeVerify.setChecked(false);material.setChecked(true);materialVerify.setChecked(false);dynamicUbo.setChecked(true);disableToasts.setChecked(true);
            Toast.makeText(this,"Reference profile: Fast Readbacks + dense memory. UMA is a separate synchronized test. System/Turnip and max clocks remain your choice.",Toast.LENGTH_LONG).show();
        });
        TextView info=new TextView(this); info.setText("Target 30 uses 64–128 KiB chunks without forced splits. Balanced splits at 2048 draws and CPU-heavy at 1024, when safe."); info.setTextColor(0xffbcbcbc);column.addView(info);
        play.setOnClickListener(v -> {
            if (busy || !moduleReady()) { refresh(); return; }
            File external=directGame();
            if(!getSharedPreferences("storage",0).getString("direct_path","").isEmpty()&&external==null){
                refresh();return;
            }
            int selected=mode.getSelectedItemPosition();
            getSharedPreferences("perf",0).edit().putInt("mode",selected).putBoolean("show_fps",showFps.isChecked())
                .putBoolean("profile_draws",profileDraws.isChecked()).apply();
            startActivity(new Intent(this,GameActivity.class).putExtra("direct_game_path",external==null?"":external.getAbsolutePath()).putExtra("perf_mode",selected).putExtra("show_fps",showFps.isChecked())
                .putExtra("gpu_timestamps",gpuTimestamps.isChecked())
                .putExtra("profile_draws",profileDraws.isChecked()).putExtra("adpf",adpf.isChecked())
                .putExtra("adaptive_idle",idle.isChecked()).putExtra("gpu_affinity",affinity.isChecked()).putExtra("gpu_prime_core",prime.isChecked())
                .putExtra("role_sched",roleSched.isChecked())
                .putExtra("async_shaders",async.isChecked()).putExtra("shader_cache",cache.isChecked())
                .putExtra("native_pipeline_cache",nativeCache.isChecked())
                .putExtra("immutable_uniform_cache",uniformCache.isChecked())
                .putExtra("stream_record",streamRecord.isChecked()).putExtra("tile_split_guard",tileGuard.isChecked())
                .putExtra("async_record",parallelRecord.isChecked()&&!streamRecord.isChecked()).putExtra("async_record_adaptive",adaptiveRecord.isChecked()).putExtra("record_split_2048",splitRecord.isChecked())
                .putExtra("async_submit_worker",submitWorker.isChecked()&&!parallelRecord.isChecked()&&!streamRecord.isChecked())
                .putExtra("direct_upload",directUpload.isChecked()&&!streamRecord.isChecked())
                .putExtra("cpu_constant_fastpath",cpuFast.isChecked())
                .putExtra("native_material",material.isChecked()).putExtra("native_material_verify",materialVerify.isChecked())
                .putExtra("pm4_bulk",pm4Bulk.isChecked()).putExtra("primitive_fast",primitiveFast.isChecked())
                .putExtra("native_rt_fast",rtFast.isChecked()).putExtra("resolve_legacy_dump",resolveLegacy.isChecked())
                .putExtra("spirv_opt",spirvOpt.isChecked()).putExtra("thread_profile",threadProfile.isChecked())
                .putExtra("spirv_persistent",shaderDisk.isChecked()).putExtra("spirv_advanced",shaderAdvanced.isChecked())
                .putExtra("triple_staging",tripleStaging.isChecked()).putExtra("multi_adpf",workerHint.isChecked())
                .putExtra("affinity_audit",affinityAudit.isChecked()).putExtra("fold_clear",foldClear.isChecked())
                .putExtra("io_offsets",ioOffsets.isChecked()).putExtra("io_history",ioHistory.isChecked())
                .putExtra("io_alias_recovery",aliasRecovery.isChecked())
                .putExtra("audio_short_lock",audioShortLock.isChecked()).putExtra("audio_profile",audioProfile.isChecked())
                .putExtra("present_profile",presentProfile.isChecked())
                .putExtra("native_renderer",nativeRenderer.isChecked()).putExtra("native_renderer_verify",nativeVerify.isChecked())
                .putExtra("dynamic_ubo",dynamicUbo.isChecked())
                .putExtra("disable_desktop_toasts",disableToasts.isChecked())
                .putExtra("skip_same_constants",skipSame.isChecked())
                .putExtra("preload_workers",preloadWorkers.getSelectedItemPosition())
                .putExtra("fifo_present",fifo.isChecked()).putExtra("avoid_geometry",geometry.isChecked())
                .putExtra("sparse_memory",sparse.isChecked()).putExtra("short_poll",quickPoll.isChecked())
                .putExtra("dense_host",dense.isChecked()).putExtra("rt_cache",rtCache.isChecked())
                .putExtra("resolve_readback",resolve.getSelectedItemPosition())
                .putExtra("memexport_enabled",memexportEnabled.isChecked()).putExtra("page_refresh",pageRefresh.isChecked())
                .putExtra("fast_memexport",memexport.isChecked()).putExtra("depth_float24",depth.isChecked())
                .putExtra("workers",workers.getSelectedItemPosition()).putExtra("texture_budget",budget.getSelectedItemPosition())
                .putExtra("anisotropy",aniso.getSelectedItemPosition())
                .putExtra("gpu_turbo",turbo.isChecked()&&android.os.Build.VERSION.SDK_INT>=29)
                .putExtra("gpu_turbo_reassert_seconds",turboIntervals[turboReassert.getSelectedItemPosition()])
                .putExtra("driver_dir",customDriver.isChecked()?getSharedPreferences("driver",0).getString("dir",""):"")
                .putExtra("driver_name",customDriver.isChecked()?getSharedPreferences("driver",0).getString("library",""):""));
        });
        home.addView(play);
        column=diagnostics;heading(diagnostics,"Diagnostics","Export logs without game assets or saves.");
        LinearLayout trials = group(diagnostics, "Last 60s tests by profile");
        testResults = new TextView(this);
        testResults.setTextIsSelectable(true);
        trials.addView(testResults);
        column=group(diagnostics,"Export & troubleshooting");
        Button share=new Button(this); share.setText("Copy performance log");
        share.setOnClickListener(v -> {
            DiagnosticShare.copyPerformance(this);
        });
        column.addView(share);
        Button fullLog=new Button(this);fullLog.setText("Save Full Diagnostics (ZIP)");
        fullLog.setOnClickListener(v->DiagnosticShare.saveToDownloads(this));
        column.addView(fullLog);
        column=controls;heading(controls,"Controls","Customize the touch overlay in the in-game menu.");
        column=group(controls,"Touch overlay");
        TextView opacity = new TextView(this); opacity.setText("Touch overlay opacity"); column.addView(opacity);
        SeekBar slider = new SeekBar(this); slider.setMax(80);
        slider.setProgress(getSharedPreferences("controls",0).getInt("opacity",45));
        slider.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener(){
            public void onStartTrackingTouch(SeekBar s){}
            public void onStopTrackingTouch(SeekBar s){}
            public void onProgressChanged(SeekBar s,int p,boolean u){
                if(u)getSharedPreferences("controls",0).edit().putInt("opacity",p).apply();
            }
        });
        column.addView(slider);
        column=home;
        TextView note = new TextView(this);
        note.setText("Test build. Use your own local game files. Select a profile in Speed and compare GAME FPS in the same scene. This installation keeps separate saves.");
        note.setTextColor(0xffbcbcbc); note.setPadding(0,dp(16),0,0); column.addView(note);
        LinearLayout[] pages={home,graphics,performance,controls,diagnostics};
        String[] labels={"Home","GPU","Speed","Touch","Logs"};
        LinearLayout nav=new LinearLayout(this);nav.setOrientation(LinearLayout.HORIZONTAL);nav.setPadding(dp(10),0,dp(10),dp(8));
        nav.setBackgroundColor(RecvxUi.PANEL);
        FrameLayout content=new FrameLayout(this);root.addView(content,new LinearLayout.LayoutParams(-1,0,1));root.addView(nav,new LinearLayout.LayoutParams(-1,-2));
        Button[] tabs=new Button[pages.length];ScrollView[] panels=new ScrollView[pages.length];
        for(int i=0;i<pages.length;i++){
            RecvxUi.styleTree(this,pages[i]);
            ScrollView panel=new ScrollView(this);panel.setFillViewport(true);panel.addView(pages[i]);panels[i]=panel;content.addView(panel,new FrameLayout.LayoutParams(-1,-1));
            final int selected=i;Button tab=new Button(this);tab.setText(labels[i]);tabs[i]=tab;nav.addView(tab,new LinearLayout.LayoutParams(0,-2,1f));tab.setOnClickListener(v->{for(int j=0;j<panels.length;j++){panels[j].setVisibility(j==selected?View.VISIBLE:View.GONE);RecvxUi.tab(this,tabs[j],j==selected);}});
        }
        for(int i=0;i<panels.length;i++){panels[i].setVisibility(i==0?View.VISIBLE:View.GONE);RecvxUi.tab(this,tabs[i],i==0);}
        RecvxUi.button(this,play,true);getWindow().setStatusBarColor(RecvxUi.BG);getWindow().setNavigationBarColor(RecvxUi.PANEL);setContentView(root);refresh();
    }
    private Spinner choice(LinearLayout column,String key,String label,String[] values,int fallback){
        TextView text=new TextView(this);text.setText(label);column.addView(text);
        Spinner spinner=new Spinner(this);
        spinner.setAdapter(new ArrayAdapter<String>(this,android.R.layout.simple_spinner_dropdown_item,values));
        spinner.setSelection(Math.min(values.length-1,Math.max(0,getSharedPreferences("perf",0).getInt(key,fallback))));
        spinner.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener(){
            public void onItemSelected(android.widget.AdapterView<?> parent,android.view.View view,int position,long id){
                getSharedPreferences("perf",0).edit().putInt(key,position).apply();
            }
            public void onNothingSelected(android.widget.AdapterView<?> parent){}
        });
        column.addView(spinner);return spinner;
    }
    private CheckBox option(LinearLayout column,String key,String label,boolean fallback){
        CheckBox box=new CheckBox(this);box.setText(label);
        box.setChecked(getSharedPreferences("perf",0).getBoolean(key,fallback));
        box.setOnCheckedChangeListener((button,checked)->getSharedPreferences("perf",0).edit().putBoolean(key,checked).apply());
        column.addView(box);return box;
    }
    private int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    private File directGame(){
        String path=getSharedPreferences("storage",0).getString("direct_path","");
        if(path.isEmpty()||android.os.Build.VERSION.SDK_INT<30||!android.os.Environment.isExternalStorageManager())return null;
        File folder=new File(path);
        if(!new File(folder,"Default.xex").isFile()||!new File(folder,"BHCV").isDirectory())return null;
        return folder;
    }
    @Override protected void onResume(){super.onResume();if(play!=null&&driverStatus!=null)refresh();}
    private void refresh() {
        if (testResults != null) {
            String recent = FrameTrial.recent(new File(getFilesDir(), "logs"));
            testResults.setText(recent.isEmpty() ? "During gameplay open MENU and select Measure GAME FPS for 60s." : recent);
        }
        boolean ready = new File(game(),"Default.xex").isFile() && new File(game(),"BHCV").isDirectory()
            && new File(game(),".recvx-verified").isFile();
        File external=directGame();
        boolean wantsDirect=!getSharedPreferences("storage",0).getString("direct_path","").isEmpty();
        boolean module = moduleReady();
        if (moduleStatus != null) {
            installedModule.setEnabled(!busy);
            selectModule.setEnabled(!busy);
            if (!busy) moduleStatus.setText(module ? "Verified module linked. Your old app is unchanged." :
                "Use your original 0.3.4 through 0.3.4.3 build. Only the game module is imported. Your saves stay in the previous app.");
        }
        play.setEnabled(module && !busy && (wantsDirect?external!=null:ready)); choose.setEnabled(!busy);
        direct.setEnabled(!busy&&android.os.Build.VERSION.SDK_INT>=30);local.setEnabled(!busy&&wantsDirect);
        String dir=getSharedPreferences("driver",0).getString("dir","");
        String library=getSharedPreferences("driver",0).getString("library","");
        boolean installed=!dir.isEmpty()&&!library.isEmpty()&&new File(dir,library).isFile();
        customDriver.setEnabled(!busy&&installed);
        if(!installed)customDriver.setChecked(false);
        installDriver.setEnabled(!busy);
        driverStatus.setText(installed?"Installed: "+getSharedPreferences("driver",0).getString("name",library)+" (restart to change)":"System Qualcomm / Android Vulkan driver");
        if(!busy)status.setText(wantsDirect?(external!=null?"Direct game folder ready. No copy required.":"Direct folder unavailable. Restore access or choose Import."):(ready?"Game folder verified.":"Select your extracted game folder (direct or import)."));
    }
    @Override public void onRequestPermissionsResult(int request,String[] permissions,int[] grants){
        super.onRequestPermissionsResult(request,permissions,grants);
        DiagnosticShare.onPermissionResult(this,request,grants);
    }
    @Override protected void onActivityResult(int request,int result,Intent data){
        super.onActivityResult(request,result,data);
        if (request == PICK_MODULE) {
            if (result == RESULT_OK && data != null && data.getData() != null)
                linkModule(data.getData());
            return;
        }
        if(request==PICK_DRIVER){
            if(result!=RESULT_OK||data==null||data.getData()==null||busy)return;
            Uri zip=data.getData();busy=true;refresh();driverStatus.setText("Importing driver ZIP...");
            new Thread(()->{
                String message;
                try(InputStream in=getContentResolver().openInputStream(zip)){
                    DriverZip.Installed installed=DriverZip.install(getFilesDir(),in);
                    boolean saved=getSharedPreferences("driver",0).edit().putString("dir",installed.dir.getAbsolutePath())
                       .putString("library",installed.library).putString("name",installed.name).putBoolean("enabled",false).commit();
                    if(!saved)throw new IOException("Could not save driver selection");
                    message="Imported. Enable custom driver to test it.";
                }catch(Exception e){message="Driver import failed: "+e.getMessage();}
                final String text=message;
                runOnUiThread(()->{busy=false;customDriver.setChecked(getSharedPreferences("driver",0).getBoolean("enabled",false));refresh();
                    Toast.makeText(this,text,Toast.LENGTH_LONG).show();});
            },"driver-import").start();
            return;
        }
        if(request==PICK_DIRECT){
            if(result!=RESULT_OK||data==null||data.getData()==null||busy)return;
            Uri tree=data.getData();
            busy=true;refresh();status.setText("Verifying existing game folder…");
            new Thread(()->{
                String message;
                try{
                    if(android.os.Build.VERSION.SDK_INT<30||!android.os.Environment.isExternalStorageManager())
                        throw new IOException("Direct access not granted");
                    if(!"com.android.externalstorage.documents".equals(tree.getAuthority()))
                        throw new IOException("Choose a folder in internal shared storage, not a cloud provider");
                    String id=DocumentsContract.getTreeDocumentId(tree);
                    if(!id.startsWith("primary:"))throw new IOException("Direct mode currently supports internal shared storage only");
                    File root=android.os.Environment.getExternalStorageDirectory().getCanonicalFile();
                    File folder=new File(root,id.substring("primary:".length())).getCanonicalFile();
                    if(!folder.getPath().startsWith(root.getPath()+File.separator))
                        throw new IOException("Select a game subfolder");
                    File xex=new File(folder,"Default.xex");
                    if(!xex.isFile()||!new File(folder,"BHCV").isDirectory()||!EXPECTED.equals(hash(xex)))
                        throw new IOException("Wrong game folder or unsupported Default.xex");
                    if(!getSharedPreferences("storage",0).edit().putString("direct_path",folder.getPath()).commit())
                        throw new IOException("Cannot save game folder");
                    message="Direct folder verified. Game files were not copied.";
                }catch(Exception e){message="Direct access failed: "+e.getMessage();}
                final String text=message;
                runOnUiThread(()->{busy=false;refresh();status.setText(text);});
            },"game-direct-verify").start();
            return;
        }
        if(request!=PICK || result!=RESULT_OK || data==null || data.getData()==null || busy)return;
        Uri tree=data.getData(); busy=true; refresh(); status.setText("Copying game files…");
        new Thread(()->{
            File temp=new File(getFilesDir(),"game-import");
            File backup=new File(getFilesDir(),"game-previous");
            String message;
            try {
                if(!game().exists() && backup.exists() && !backup.renameTo(game()))
                    throw new IOException("Could not restore previous game");
                delete(temp); if(!temp.mkdirs())throw new IOException("Cannot create import folder");
                copyTree(tree,DocumentsContract.getTreeDocumentId(tree),temp,0);
                File xex=new File(temp,"Default.xex");
                if(!xex.isFile() || !new File(temp,"BHCV").isDirectory())
                    throw new IOException("Select the root folder containing Default.xex and BHCV");
                if(!EXPECTED.equals(hash(xex)))throw new IOException("Default.xex differs from the supported version");
                if(!new File(temp,".recvx-verified").createNewFile())throw new IOException("Cannot mark import verified");
                delete(backup);
                if(game().exists() && !game().renameTo(backup))throw new IOException("Cannot replace previous import");
                if(!temp.renameTo(game())){
                    if(backup.exists())backup.renameTo(game());
                    throw new IOException("Cannot activate imported folder");
                }
                delete(backup);
                getSharedPreferences("storage",0).edit().remove("direct_path").apply();
                message="Game imported and XEX hash verified.";
            }catch(Exception e){
                delete(temp); message="Import failed: "+e.getMessage();
            }
            final String text=message;
            runOnUiThread(()->{busy=false;refresh();status.setText(text);});
        },"game-import").start();
    }
    private void copyTree(Uri tree,String id,File dest,int depth)throws Exception{
        if(depth>64)throw new IOException("Folder nesting too deep");
        Uri children=DocumentsContract.buildChildDocumentsUriUsingTree(tree,id);
        String[] cols={DocumentsContract.Document.COLUMN_DOCUMENT_ID,DocumentsContract.Document.COLUMN_DISPLAY_NAME,DocumentsContract.Document.COLUMN_MIME_TYPE};
        try(Cursor c=getContentResolver().query(children,cols,null,null,null)){
            if(c==null)throw new IOException("Cannot read folder");
            byte[] buf=new byte[256*1024];
            while(c.moveToNext()){
                String child=c.getString(0),name=c.getString(1),mime=c.getString(2);
                if(name==null||name.isEmpty()||name.equals(".")||name.equals("..")||name.contains("/")||name.contains("\\")||name.equals(".recvx-verified"))
                    throw new IOException("Invalid file name");
                File target=new File(dest,name);
                if(target.exists())throw new IOException("Duplicate file: "+name);
                if(DocumentsContract.Document.MIME_TYPE_DIR.equals(mime)){
                    if(!target.mkdir())throw new IOException("Cannot create folder "+name);
                    copyTree(tree,child,target,depth+1);
                }else{
                    Uri uri=DocumentsContract.buildDocumentUriUsingTree(tree,child);
                    try(InputStream in=getContentResolver().openInputStream(uri);OutputStream out=new FileOutputStream(target)){
                        if(in==null)throw new IOException("Cannot open "+name);
                        int n;while((n=in.read(buf))!=-1)out.write(buf,0,n);
                    }
                }
            }
        }
    }
    private static String hash(File f)throws Exception{
        MessageDigest d=MessageDigest.getInstance("SHA-256");
        try(InputStream in=new FileInputStream(f)){byte[] b=new byte[65536];int n;while((n=in.read(b))!=-1)d.update(b,0,n);}
        StringBuilder s=new StringBuilder();for(byte b:d.digest())s.append(String.format(Locale.ROOT,"%02x",b&255));return s.toString();
    }
    private static void delete(File f){
        File[] children=f.listFiles();if(children!=null)for(File c:children)delete(c);
        if(f.exists())f.delete();
    }
}
