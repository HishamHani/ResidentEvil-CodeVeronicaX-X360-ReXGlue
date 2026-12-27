package com.recvx.android;

import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.os.Build;
import android.os.PowerManager;
import android.widget.TextView;
import java.util.Locale;
import android.view.*;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.RelativeLayout;
import android.app.AlertDialog;
import android.hardware.input.InputManager;
import android.widget.LinearLayout;
import android.widget.CheckBox;
import android.widget.SeekBar;
import android.content.SharedPreferences;
import org.libsdl.app.SDLActivity;

public final class GameActivity extends SDLActivity {
    private TouchPad touch;
    private TextView fps;
    private Button menuButton;
    private LinearLayout editorBar;
    private TextView editorSelection;
    private AlertDialog settingsDialog;
    private InputManager inputManager;
    private boolean listening, showTouch=true, autoHide=false, showFps=true;
    private final InputManager.InputDeviceListener deviceListener=new InputManager.InputDeviceListener(){
        public void onInputDeviceAdded(int id){refreshTouchVisibility();}
        public void onInputDeviceRemoved(int id){refreshTouchVisibility();}
        public void onInputDeviceChanged(int id){refreshTouchVisibility();}
    };
    private SharedPreferences controlsPrefs(){return getSharedPreferences("controls",0);}
    private boolean physicalGamepad(InputDevice d){
        return d!=null&&!d.isVirtual()&&
            (((d.getSources()&InputDevice.SOURCE_GAMEPAD)==InputDevice.SOURCE_GAMEPAD)||
             ((d.getSources()&InputDevice.SOURCE_JOYSTICK)==InputDevice.SOURCE_JOYSTICK));
    }
    private boolean physicalGamepadConnected(){
        if(inputManager==null)return false;
        for(int id:inputManager.getInputDeviceIds())if(physicalGamepad(inputManager.getInputDevice(id)))return true;
        return false;
    }
    private void refreshTouchVisibility(){
        if(touch==null)return;
        boolean visible=touch.isEditing()||(showTouch&&!(autoHide&&physicalGamepadConnected()));
        if(touch.getVisibility()!=(visible?View.VISIBLE:View.GONE)){
            touch.releaseAll();touch.setVisibility(visible?View.VISIBLE:View.GONE);
        }
    }
    private int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    private void setFpsVisible(boolean value){
        showFps=value;controlsPrefs().edit().putBoolean("show_fps_live",value).apply();
        if(fps!=null){fps.setVisibility(value?View.VISIBLE:View.GONE);if(value)startFps();else stopFps();}
    }
    private void startEditor(){
        if(touch==null||editorBar!=null)return;
        touch.setEditing(true);refreshTouchVisibility();
        editorBar=new LinearLayout(this);editorBar.setGravity(Gravity.CENTER);editorBar.setBackground(RecvxUi.round(this,0xe5262626,14,RecvxUi.BORDER));
        editorSelection=new TextView(this);editorSelection.setTextColor(0xfff3d18a);editorSelection.setPadding(dp(8),0,dp(8),0);
        editorBar.addView(editorSelection);
        Button smaller=new Button(this);smaller.setText("−");editorBar.addView(smaller);
        Button bigger=new Button(this);bigger.setText("+");editorBar.addView(bigger);
        Button done=new Button(this);done.setText("Done");editorBar.addView(done);RecvxUi.button(this,smaller,false);RecvxUi.button(this,bigger,false);RecvxUi.button(this,done,true);
        Runnable update=()->editorSelection.setText(touch.selectedLabel()+"  "+touch.selectedScale()+"%");
        touch.setSelectionChanged(update);update.run();
        smaller.setOnClickListener(v->{touch.setSelectedScale(touch.selectedScale()-5);update.run();});
        bigger.setOnClickListener(v->{touch.setSelectedScale(touch.selectedScale()+5);update.run();});
        done.setOnClickListener(v->finishEditor());
        RelativeLayout.LayoutParams ep=new RelativeLayout.LayoutParams(-2,-2);
        ep.addRule(RelativeLayout.CENTER_HORIZONTAL);ep.addRule(RelativeLayout.ALIGN_PARENT_TOP);
        mLayout.addView(editorBar,ep);menuButton.setVisibility(View.GONE);
    }
    private void finishEditor(){
        if(editorBar==null)return;
        touch.setSelectionChanged(null);touch.setEditing(false);
        mLayout.removeView(editorBar);editorBar=null;editorSelection=null;
        menuButton.setVisibility(View.VISIBLE);refreshTouchVisibility();
    }
    private void check(LinearLayout box,String label,boolean value,android.widget.CompoundButton.OnCheckedChangeListener listener){
        CheckBox c=new CheckBox(this);c.setText(label);c.setChecked(value);box.addView(c);c.setOnCheckedChangeListener(listener);
    }
    private void slide(LinearLayout box,String label,int min,int max,int value,java.util.function.IntConsumer apply){
        TextView text=new TextView(this);text.setText(label+"  "+value+"%");box.addView(text);
        SeekBar bar=new SeekBar(this);bar.setMax(max-min);bar.setProgress(value-min);box.addView(bar);
        bar.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener(){
            public void onProgressChanged(SeekBar b,int p,boolean user){text.setText(label+"  "+(p+min)+"%");if(user)apply.accept(p+min);}
            public void onStartTrackingTouch(SeekBar b){}
            public void onStopTrackingTouch(SeekBar b){}
        });
    }
    private void showSettings(){
        if(touch==null||editorBar!=null||(settingsDialog!=null&&settingsDialog.isShowing()))return;
        cancelTrial();
        touch.releaseAll();
        LinearLayout box=new LinearLayout(this);box.setOrientation(LinearLayout.VERTICAL);box.setPadding(dp(18),dp(8),dp(18),dp(8));
        TextView title=new TextView(this);title.setText("TOUCH CONTROLS");title.setTextSize(15);title.setTypeface(null,android.graphics.Typeface.BOLD);title.setTextColor(RecvxUi.ACCENT);box.addView(title);
        check(box,"Show touch controls",showTouch,(b,v)->{showTouch=v;controlsPrefs().edit().putBoolean("show_touch",v).apply();refreshTouchVisibility();});
        check(box,"Auto-hide with physical gamepad",autoHide,(b,v)->{autoHide=v;controlsPrefs().edit().putBoolean("auto_hide",v).apply();refreshTouchVisibility();});
        slide(box,"Global scale",60,150,touch.getGlobalScale(),touch::setGlobalScale);
        slide(box,"Opacity",0,80,touch.getOpacity(),touch::persistOpacity);
        Button edit=new Button(this);edit.setText("Edit individual buttons");box.addView(edit);
        edit.setOnClickListener(v->{settingsDialog.dismiss();startEditor();});
        Button reset=new Button(this);reset.setText("Reset touch layout");box.addView(reset);
        reset.setOnClickListener(v->{touch.resetLayout();settingsDialog.dismiss();showSettings();});
        TextView perf=new TextView(this);perf.setText("PERFORMANCE & DIAGNOSTICS");perf.setTextSize(15);perf.setTypeface(null,android.graphics.Typeface.BOLD);perf.setTextColor(RecvxUi.ACCENT);box.addView(perf);
        check(box,"Show GAME / PRESENT FPS and frame time",showFps,(b,v)->setFpsVisible(v));
        Button test = new Button(this);
        test.setText("Measure GAME FPS for 60s");
        box.addView(test);
        test.setOnClickListener(v -> {
            settingsDialog.dismiss();
            trial = new FrameTrial();
            fps.setVisibility(View.VISIBLE);
            startFps();
        });
        TextView hint = new TextView(this);
        hint.setText("Play the same scene for one minute. Opening MENU or leaving the game cancels the test. Results appear in Logs.");
        box.addView(hint);
        if(Build.VERSION.SDK_INT>=29)check(box,"Request GPU turbo (thermal protection remains active)",turboRequested,(b,v)->{turboRequested=v;logTurbo("live_setting requested="+v);refreshTurbo();});
        Button export=new Button(this);export.setText("Save Full Diagnostics (ZIP)");box.addView(export);export.setOnClickListener(v->{settingsDialog.dismiss();DiagnosticShare.saveToDownloads(this);});
        Button copy=new Button(this);copy.setText("Copy performance log");box.addView(copy);copy.setOnClickListener(v->{settingsDialog.dismiss();DiagnosticShare.copyPerformance(this);});
        TextView note=new TextView(this);note.setText("Vulkan driver, shader workers and memory settings require relaunch. Frame generation is not implemented.");box.addView(note);
        RecvxUi.styleTree(this,box);
        android.widget.ScrollView scroll=new android.widget.ScrollView(this);scroll.addView(box);
        settingsDialog=new AlertDialog.Builder(this).setTitle("RECVX / Quick settings").setView(scroll).setPositiveButton("Close",null).create();
        settingsDialog.setOnDismissListener(d->{touch.releaseAll();refreshTouchVisibility();});
        settingsDialog.show();
    }
    @Override public boolean dispatchKeyEvent(KeyEvent event){
        if(event.getKeyCode()==KeyEvent.KEYCODE_BUTTON_MODE&&physicalGamepad(event.getDevice())){
            if(event.getAction()==KeyEvent.ACTION_DOWN&&event.getRepeatCount()==0){if(editorBar!=null)finishEditor();else showSettings();}
            return true;
        }
        return super.dispatchKeyEvent(event);
    }
    private final Handler fpsHandler = new Handler(Looper.getMainLooper());
    private long lastGuest=-1, lastHost=-1, lastTime=0;
    private boolean fpsRunning;
    private FrameTrial trial;
    private void cancelTrial() {
        if (trial == null) return;
        trial = null;
        if (!showFps) {
            stopFps();
            fps.setVisibility(View.GONE);
        }
    }
    private void measure(long now, long guest, long host) {
        if (trial == null || !hasWindowFocus()) return;
        FrameTrial.State state = trial.update(now, guest, host);
        if (state == FrameTrial.State.ACTIVE) {
            fps.append("  |  TEST " + trial.secondsLeft() + "s");
            return;
        }
        if (state == FrameTrial.State.INVALID) {
            cancelTrial();
            android.widget.Toast.makeText(this, "Frame counters reset. Start a new test.", android.widget.Toast.LENGTH_SHORT).show();
            return;
        }
        int mode = getIntent().getIntExtra("perf_mode", 26);
        String result = trial.report(mode);
        cancelTrial();
        java.io.File logs = new java.io.File(getFilesDir(), "logs");
        new Thread(() -> {
            try {
                FrameTrial.save(logs, mode, result);
                runOnUiThread(() -> showResult(result));
            } catch (java.io.IOException e) {
                runOnUiThread(() -> showResult(result + "\nUnable to save to Logs."));
            }
        }, "SaveFrameTrial").start();
    }
    private void showResult(String result) {
        if (isDestroyed() || isFinishing()) return;
        new AlertDialog.Builder(this).setTitle("GAME FPS test").setMessage(result)
            .setPositiveButton("Close", null).show();
    }
    private static native long nativeFrameCount(boolean host);
    // Result: 1 = request sent to void AdrenoTools function (not verified),
    // 0 = native game not ready / no active request, -1 = loader unavailable.
    private static native int nativeSetGpuTurbo(boolean enabled,boolean reassert);
    private boolean turboRequested, turboResumed, turboSent, turboThermalTrip;
    private int lastTurboResult=Integer.MIN_VALUE;
    private long turboLastDispatchMs;
    private int turboReassertSeconds=5;
    private final Handler turboHandler=new Handler(Looper.getMainLooper());
    private void logTurbo(String message){
        String line=System.currentTimeMillis()+" RECVX PERF: gpu_turbo "+message;
        android.util.Log.i("RECVX",line);
        java.io.File directory=new java.io.File(getFilesDir(),"logs");
        directory.mkdirs();
        try(java.io.FileOutputStream out=new java.io.FileOutputStream(new java.io.File(directory,"gpu-clocks.log"),true)){
            out.write((line+"\n").getBytes(java.nio.charset.StandardCharsets.UTF_8));
        }catch(java.io.IOException ignored){}
    }
    private void releaseTurbo(String reason){
        if(!turboSent)return;
        int result=-1;
        try{result=nativeSetGpuTurbo(false,false);}catch(UnsatisfiedLinkError ignored){}
        turboSent=false;lastTurboResult=Integer.MIN_VALUE;turboLastDispatchMs=0;
        logTurbo("release="+reason+" dispatch="+result);
    }
    private final Runnable checkTurbo=new Runnable(){
        @Override public void run(){
            if(!turboRequested||!turboResumed||!hasWindowFocus()||turboThermalTrip)return;
            int thermal;
            try{
                PowerManager pm=(PowerManager)getSystemService(POWER_SERVICE);
                if(pm==null)throw new IllegalStateException("No power service");
                thermal=pm.getCurrentThermalStatus();
            }catch(RuntimeException e){
                turboThermalTrip=true;releaseTurbo("thermal_status_unavailable");
                logTurbo("disabled: thermal status unavailable");return;
            }
            if(thermal>=PowerManager.THERMAL_STATUS_MODERATE){
                turboThermalTrip=true;releaseTurbo("thermal_warning");
                logTurbo("thermal_status="+thermal+" disabled_until_next_launch");
                return;
            }
            long now=SystemClock.elapsedRealtime();
            final long intervalMs=turboReassertSeconds*1000L;
            final boolean reassert=turboSent && intervalMs>0 && now-turboLastDispatchMs>=intervalMs;
            if(!turboSent||reassert){
                int result=-1;
                try{result=nativeSetGpuTurbo(true,reassert);}catch(UnsatisfiedLinkError ignored){}
                if(reassert||result!=lastTurboResult){
                    logTurbo((reassert?"reassert_dispatch=":"enable_dispatch=")+result+" thermal_status="+thermal+
                        " interval_s="+turboReassertSeconds+" actual_frequency_unverified");lastTurboResult=result;
                }
                turboSent=result==1;
                if(turboSent)turboLastDispatchMs=SystemClock.elapsedRealtime();
                if(result<0)return;
            }
            // Keep thermal polling at most two seconds apart, even if the
            // reassert interval is much longer or disabled.
            long delay=2000L;
            if(turboSent&&intervalMs>0)
                delay=Math.min(delay,Math.max(1L,intervalMs-(SystemClock.elapsedRealtime()-turboLastDispatchMs)));
            turboHandler.postDelayed(this,delay);
        }
    };
    private void refreshTurbo(){
        turboHandler.removeCallbacks(checkTurbo);
        if(turboRequested&&turboResumed&&hasWindowFocus()&&!turboThermalTrip)
            turboHandler.post(checkTurbo);
        else releaseTurbo("not_foreground");
    }
    private final Runnable sampleFps = new Runnable() {
        @Override public void run() {
            if (!fpsRunning || fps==null) return;
            try {
                long guest=nativeFrameCount(false), host=nativeFrameCount(true);
                long now=SystemClock.elapsedRealtime();
                if(lastGuest>=0 && guest>=lastGuest && host>=lastHost && now>lastTime) {
                    double dt=(now-lastTime)/1000.0;
                    double game=(guest-lastGuest)/dt;
                    fps.setText(String.format(Locale.US,"GAME %.1f FPS  |  HOST %.1f  |  %s ms",game,(host-lastHost)/dt,game>0?String.format(Locale.US,"%.1f",1000/game):"—"));
                } else fps.setText("GAME — FPS  |  PRESENT —");
                measure(now, guest, host);
                lastGuest=guest;lastHost=host;lastTime=now;
            } catch(UnsatisfiedLinkError e) {
                fps.setText("FPS unavailable");
                cancelTrial();
                fpsRunning=false;return;
            }
            if (fpsRunning) fpsHandler.postDelayed(this,1000);
        }
    };
    private void startFps(){
        if(fps==null||fpsRunning||(!showFps && trial==null))return;
        lastGuest=lastHost=-1;lastTime=0;fpsRunning=true;
        fpsHandler.post(sampleFps);
    }
    private void stopFps(){
        fpsRunning=false;fpsHandler.removeCallbacks(sampleFps);
    }
    static native void nativeTouchState(int buttons,int lt,int rt,float lx,float ly,float rx,float ry);
    private String gameModule;
    @Override protected String[] getLibraries(){
        return new String[]{"c++_shared","SDL3","rexruntime"};
    }
    @Override public void loadLibraries() {
        super.loadLibraries();
        java.io.File bundled = new java.io.File(getApplicationInfo().nativeLibraryDir, "librecvx.so");
        try {
            gameModule = (bundled.isFile() ? bundled : LocalModule.verify(getNoBackupFilesDir()))
                .getAbsolutePath();
        } catch (java.io.IOException e) {
            throw new UnsatisfiedLinkError(e.getMessage());
        }
        System.load(gameModule);
    }
    @Override protected String getMainSharedObject() { return gameModule; }
    @Override protected String[] getArguments(){
        int mode=getIntent().getIntExtra("perf_mode",26);
        boolean target30 = mode == 26;
        boolean timestamps = getIntent().getBooleanExtra("gpu_timestamps",false);
        boolean stream = !timestamps && (target30 || getIntent().getBooleanExtra("stream_record",false));
        boolean reuse=target30 || (mode>=10 && mode<=12);
        boolean textureReuse=target30 || (mode>=19 && mode<=25);
        boolean constantReuse=mode==17||mode==18||textureReuse;
        boolean mobile=mode>=13&&mode<=26;
        boolean balanced=mode==6||reuse||mobile;
        boolean deferred=mode==2||balanced||mode==9;
        boolean directFence=balanced||mode==8;
        int split=mode==21?1300:(mode==14||mode==22)?0:(mode==18||mode==20||mode==23)?1024:(mode==12||mobile)?4096:mode==11?256:mode==3?128:mode==4?512:(balanced||mode==9?1024:0);
        if (target30) split=0;
        else if(getIntent().getBooleanExtra("record_split_2048",true))split=2048;
        int shaderWorkers=mode==15?4:(balanced||mode==7?2:-1);
        int workers=getIntent().getIntExtra("workers",0);
        if(workers==1)shaderWorkers=-1;else if(workers==2)shaderWorkers=2;else if(workers==3)shaderWorkers=4;else if(workers==4)shaderWorkers=5;
        int budget=getIntent().getIntExtra("texture_budget",0);
        int soft=budget==2?768:budget==1?512:384;
        int hard=budget==2?1536:budget==1?1024:768;
        int aniso=getIntent().getIntExtra("anisotropy",0);
        boolean expand=getIntent().getBooleanExtra("avoid_geometry",false);
        int resolve=getIntent().getIntExtra("resolve_readback",0);
        String[] args=new String[]{"--log_level=info", "--recvx_short_gpu_poll="+(mode==1||mode==2||getIntent().getBooleanExtra("short_poll",false)),
            "--vulkan_submit_on_primary_buffer_end="+(!deferred),
            "--recvx_midframe_draws="+split,
            "--vulkan_pipeline_creation_threads="+shaderWorkers,
            "--recvx_direct_fence_status="+directFence,
            "--recvx_dedup_index_bind="+reuse,
            "--recvx_reuse_constants="+constantReuse,
            "--recvx_skip_same_constants="+getIntent().getBooleanExtra("skip_same_constants",false),
            "--recvx_pm4_bulk="+getIntent().getBooleanExtra("pm4_bulk",false),
            "--recvx_primitive_fast="+getIntent().getBooleanExtra("primitive_fast",false),
            "--recvx_native_rt_fast="+getIntent().getBooleanExtra("native_rt_fast",false),
            "--recvx_resolve_profile="+getIntent().getBooleanExtra("profile_draws",false),
            "--recvx_resolve_legacy_dump="+getIntent().getBooleanExtra("resolve_legacy_dump",false),
            "--recvx_spirv_opt="+getIntent().getBooleanExtra("spirv_opt",true),
            "--recvx_spirv_persistent="+getIntent().getBooleanExtra("spirv_persistent",true),
            "--recvx_spirv_advanced="+getIntent().getBooleanExtra("spirv_advanced",false),
            "--recvx_triple_staging="+getIntent().getBooleanExtra("triple_staging",true),
            "--recvx_fold_clear="+getIntent().getBooleanExtra("fold_clear",true),
            "--recvx_io_offsets="+getIntent().getBooleanExtra("io_offsets",true),
            "--recvx_io_history="+getIntent().getBooleanExtra("io_history",true),
            "--recvx_io_alias_recovery="+getIntent().getBooleanExtra("io_alias_recovery",false),
            "--recvx_audio_short_lock="+getIntent().getBooleanExtra("audio_short_lock",true),
            "--recvx_audio_profile="+getIntent().getBooleanExtra("audio_profile",false),
            "--recvx_present_profile="+getIntent().getBooleanExtra("present_profile",false),
            "--recvx_thread_profile="+getIntent().getBooleanExtra("thread_profile",false),
            "--recvx_native_material="+getIntent().getBooleanExtra("native_material",true),
            "--recvx_native_material_verify="+getIntent().getBooleanExtra("native_material_verify",false),
            "--recvx_native_renderer="+getIntent().getBooleanExtra("native_renderer",true),
            "--recvx_native_renderer_verify="+getIntent().getBooleanExtra("native_renderer_verify",false),
            "--recvx_gpu_timestamps="+timestamps,
            "--recvx_frame30="+target30,
            "--recvx_stream_record="+stream,
            "--recvx_tile_split_guard="+getIntent().getBooleanExtra("tile_split_guard",false),
            "--recvx_async_record="+(getIntent().getBooleanExtra("async_record",true) && !stream && !target30),
            "--recvx_async_record_adaptive="+getIntent().getBooleanExtra("async_record_adaptive",true),
            "--recvx_async_submit_worker="+(getIntent().getBooleanExtra("async_submit_worker",false) && !stream && !target30),
            "--recvx_direct_upload="+(getIntent().getBooleanExtra("direct_upload",false) && !stream && !target30),
            "--recvx_cpu_constant_fastpath="+getIntent().getBooleanExtra("cpu_constant_fastpath",true),
            "--recvx_dynamic_ubo="+getIntent().getBooleanExtra("dynamic_ubo",true),
            "--recvx_disable_desktop_toasts="+getIntent().getBooleanExtra("disable_desktop_toasts",true),
            "--recvx_reuse_texture_sets="+textureReuse,
            "--vulkan_dynamic_rendering="+(mode!=16),
            "--recvx_profile_draws="+getIntent().getBooleanExtra("profile_draws",false),
            "--clear_memory_page_state="+(mode!=5&&getIntent().getBooleanExtra("page_refresh",true)),
            "--recvx_dense_host_memory="+(resolve==3||getIntent().getBooleanExtra("dense_host",false)),
            "--recvx_uma_resolve="+(resolve==3),
            "--readback_resolve="+(resolve==1?"fast":resolve>=2?"full":"none"),
            "--recvx_render_pipeline_cache="+getIntent().getBooleanExtra("rt_cache",true),
            "--readback_memexport="+getIntent().getBooleanExtra("memexport_enabled",true),
            "--render_target_path_vulkan=fbo",
            "--swap_post_effect=none",
            "--async_shader_compilation="+getIntent().getBooleanExtra("async_shaders",true),
            "--store_shaders="+getIntent().getBooleanExtra("shader_cache",true),
            "--recvx_native_pipeline_cache="+getIntent().getBooleanExtra("native_pipeline_cache",true),
            "--recvx_immutable_uniform_cache="+(!getIntent().getBooleanExtra("dynamic_ubo",true)&&getIntent().getBooleanExtra("immutable_uniform_cache",false)),
            "--recvx_precompile_workers="+(getIntent().getIntExtra("preload_workers",0)==1?2:
                getIntent().getIntExtra("preload_workers",0)==2?6:getIntent().getIntExtra("preload_workers",0)==3?0:getIntent().getIntExtra("preload_workers",0)==4?5:4),
            "--vulkan_allow_present_mode_immediate="+(!getIntent().getBooleanExtra("fifo_present",false)),
            "--vulkan_allow_present_mode_mailbox="+(!getIntent().getBooleanExtra("fifo_present",false)),
            "--vulkan_allow_present_mode_fifo_relaxed="+(!getIntent().getBooleanExtra("fifo_present",false)),
            "--vulkan_sparse_shared_memory="+getIntent().getBooleanExtra("sparse_memory",true),
            "--vulkan_force_expand_point_sprites_in_vs="+expand,
            "--vulkan_force_expand_rectangle_lists_in_vs="+expand,
            "--vulkan_force_convert_quad_lists_to_triangle_lists="+expand,
            "--readback_memexport_fast="+getIntent().getBooleanExtra("fast_memexport",true),
            "--depth_float24_convert_in_pixel_shader="+getIntent().getBooleanExtra("depth_float24",false),
            "--texture_cache_memory_limit_soft="+soft,
            "--texture_cache_memory_limit_hard="+hard,
            "--anisotropic_override="+(aniso==1?-1:aniso==2?0:3),
            "--recvx-direct-game="+(getIntent().getStringExtra("direct_game_path")==null?"":getIntent().getStringExtra("direct_game_path")),
            "--recvx-driver-dir="+getIntent().getStringExtra("driver_dir"),
            "--recvx-driver-name="+getIntent().getStringExtra("driver_name"),
            "--recvx-driver-hooks="+getApplicationInfo().nativeLibraryDir,
            "--recvx-mobile-hint="+getIntent().getBooleanExtra("adpf",true),
            "--recvx-mobile-multi-hint="+getIntent().getBooleanExtra("multi_adpf",true),
            "--recvx-mobile-affinity-audit="+getIntent().getBooleanExtra("affinity_audit",true),
            "--recvx-mobile-idle="+getIntent().getBooleanExtra("adaptive_idle",true),
            "--recvx-mobile-affinity="+getIntent().getBooleanExtra("gpu_affinity",false),
            "--recvx-mobile-role-sched="+getIntent().getBooleanExtra("role_sched",true),
            "--recvx-mobile-prime="+getIntent().getBooleanExtra("gpu_prime_core",true)};
        writeSessionSettings(args);
        return args;
    }
    private void writeSessionSettings(String[] args){
        java.io.File directory=new java.io.File(getFilesDir(),"logs");
        directory.mkdirs();
        StringBuilder data=new StringBuilder("Session start epoch ms: "+System.currentTimeMillis()+"\n");
        data.append("Device: ").append(Build.MANUFACTURER).append(' ').append(Build.MODEL)
            .append("\nAndroid API: ").append(Build.VERSION.SDK_INT).append("\n");
        try{data.append("App version: ").append(getPackageManager().getPackageInfo(getPackageName(),0).versionName).append('\n');}
        catch(Exception ignored){}
        data.append("Performance mode index: ").append(getIntent().getIntExtra("perf_mode",26)).append('\n');
        data.append("Requested GPU turbo: ").append(getIntent().getBooleanExtra("gpu_turbo",false)).append('\n');
        data.append("GPU turbo reassert seconds: ").append(Math.max(0,Math.min(30,getIntent().getIntExtra("gpu_turbo_reassert_seconds",5)))).append('\n');
        for(String arg:args){
            if(arg.startsWith("--recvx-direct-game=")){
                data.append("Direct game folder: ").append(arg.length()>"--recvx-direct-game=".length()).append('\n');continue;
            }
            if(arg.startsWith("--recvx-driver-dir=")||arg.startsWith("--recvx-driver-hooks="))continue;
            data.append(arg).append('\n');
        }
        try(java.io.FileOutputStream out=new java.io.FileOutputStream(new java.io.File(directory,"session-settings.txt"),false)){
            out.write(data.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8));
        }catch(java.io.IOException ignored){}
    }
    // SDL may request an orientation from the game hints. Keep gameplay landscape.
    @Override public void setRequestedOrientation(int requestedOrientation){
        super.setRequestedOrientation(android.content.pm.ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE);
    }
    @Override public void onRequestPermissionsResult(int request,String[] permissions,int[] grants){
        super.onRequestPermissionsResult(request,permissions,grants);
        DiagnosticShare.onPermissionResult(this,request,grants);
    }
    @Override protected void onCreate(Bundle state){
        setRequestedOrientation(android.content.pm.ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE);
        super.onCreate(state);
        turboRequested=Build.VERSION.SDK_INT>=29&&getIntent().getBooleanExtra("gpu_turbo",false);
        turboReassertSeconds=Math.max(0,Math.min(30,getIntent().getIntExtra("gpu_turbo_reassert_seconds",5)));
        if(turboRequested)logTurbo("session_start requested=true interval_s="+turboReassertSeconds);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        if(mLayout==null)return;
        // Apply the requested visible-touch defaults once on this update, then
        // respect future user changes. Preserve positions and global scale.
        if(!controlsPrefs().getBoolean("ui1_touch_defaults_applied",false)){
            SharedPreferences.Editor defaults=controlsPrefs().edit().putBoolean("show_touch",true)
                .putBoolean("auto_hide",false).putBoolean("ui1_touch_defaults_applied",true);
            if(controlsPrefs().getInt("opacity",45)==0)defaults.putInt("opacity",45);
            defaults.apply();
        }
        touch=new TouchPad(this);
        touch.setOpacity(controlsPrefs().getInt("opacity",45));
        mLayout.addView(touch,new RelativeLayout.LayoutParams(-1,-1));
        showTouch=controlsPrefs().getBoolean("show_touch",true);
        autoHide=controlsPrefs().getBoolean("auto_hide",false);
        showFps=controlsPrefs().getBoolean("show_fps_live",getIntent().getBooleanExtra("show_fps",true));
        inputManager=(InputManager)getSystemService(INPUT_SERVICE);
        menuButton=new Button(this);menuButton.setText("MENU");RecvxUi.button(this,menuButton,false);menuButton.setTextSize(11);
        RelativeLayout.LayoutParams p=new RelativeLayout.LayoutParams(-2,-2);
        p.addRule(RelativeLayout.CENTER_HORIZONTAL);p.addRule(RelativeLayout.ALIGN_PARENT_TOP);
        mLayout.addView(menuButton,p);
        {
            fps=new TextView(this);
            fps.setText("GAME — FPS  |  PRESENT —");
            fps.setTextSize(11);
            fps.setTextColor(0xfff3d18a);
            fps.setBackground(RecvxUi.round(this,0xb0202020,8,0x99665638));
            fps.setPadding(12,5,12,5);
            fps.setClickable(false);fps.setFocusable(false);
            RelativeLayout.LayoutParams fp=new RelativeLayout.LayoutParams(-2,-2);
            fp.addRule(RelativeLayout.CENTER_HORIZONTAL);
            fp.addRule(RelativeLayout.ALIGN_PARENT_BOTTOM);
            fp.bottomMargin=Math.round(8*getResources().getDisplayMetrics().density);
            mLayout.addView(fps,fp);
        }
        fps.setVisibility(showFps?View.VISIBLE:View.GONE);
        menuButton.setOnClickListener(v->showSettings());refreshTouchVisibility();
    }
    @Override protected void onResume(){super.onResume();if(inputManager!=null&&!listening){inputManager.registerInputDeviceListener(deviceListener,new Handler(Looper.getMainLooper()));listening=true;}refreshTouchVisibility();startFps();turboResumed=true;refreshTurbo();}
    @Override public void onWindowFocusChanged(boolean focused){
        super.onWindowFocusChanged(focused);refreshTurbo();
        if (!focused) cancelTrial();
    }
    @Override protected void onPause(){
        cancelTrial();
        turboResumed=false;turboHandler.removeCallbacks(checkTurbo);releaseTurbo("pause");
        if(listening){inputManager.unregisterInputDeviceListener(deviceListener);listening=false;}
        stopFps();if(touch!=null)touch.releaseAll();super.onPause();
    }
    @Override protected void onDestroy(){
        turboResumed=false;turboHandler.removeCallbacks(checkTurbo);releaseTurbo("destroy");
        if(listening){inputManager.unregisterInputDeviceListener(deviceListener);listening=false;}
        if(settingsDialog!=null&&settingsDialog.isShowing())settingsDialog.dismiss();
        stopFps();if(touch!=null)touch.releaseAll();super.onDestroy();
    }
}
