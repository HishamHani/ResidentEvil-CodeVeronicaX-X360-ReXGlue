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
import org.libsdl.app.SDLActivity;

public final class GameActivity extends SDLActivity {
    private TouchPad touch;
    private TextView fps;
    private final Handler fpsHandler = new Handler(Looper.getMainLooper());
    private long lastGuest=-1, lastHost=-1, lastTime=0;
    private boolean fpsRunning;
    private static native long nativeFrameCount(boolean host);
    // Result: 1 = request sent to void AdrenoTools function (not verified),
    // 0 = native game not ready / no active request, -1 = loader unavailable.
    private static native int nativeSetGpuTurbo(boolean enabled);
    private boolean turboRequested, turboResumed, turboSent, turboThermalTrip;
    private int lastTurboResult=Integer.MIN_VALUE;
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
        try{result=nativeSetGpuTurbo(false);}catch(UnsatisfiedLinkError ignored){}
        turboSent=false;lastTurboResult=Integer.MIN_VALUE;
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
            if(!turboSent){
                int result=-1;
                try{result=nativeSetGpuTurbo(true);}catch(UnsatisfiedLinkError ignored){}
                if(result!=lastTurboResult){
                    logTurbo("enable_dispatch="+result+" thermal_status="+thermal+
                        " actual_frequency_unverified");lastTurboResult=result;
                }
                turboSent=result==1;
                if(result<0)return;
            }
            turboHandler.postDelayed(this,2000);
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
                    fps.setText(String.format(Locale.US,"GAME %.1f FPS  |  PRESENT %.1f", (guest-lastGuest)/dt,(host-lastHost)/dt));
                } else fps.setText("GAME — FPS  |  PRESENT —");
                lastGuest=guest;lastHost=host;lastTime=now;
            } catch(UnsatisfiedLinkError e) {
                fps.setText("FPS unavailable");
                fpsRunning=false;return;
            }
            fpsHandler.postDelayed(this,1000);
        }
    };
    private void startFps(){
        if(fps==null||fpsRunning)return;
        lastGuest=lastHost=-1;lastTime=0;fpsRunning=true;
        fpsHandler.post(sampleFps);
    }
    private void stopFps(){
        fpsRunning=false;fpsHandler.removeCallbacks(sampleFps);
    }
    static native void nativeTouchState(int buttons,int lt,int rt,float lx,float ly,float rx,float ry);
    @Override protected String[] getLibraries(){
        return new String[]{"c++_shared","SDL3","rexruntime","recvx"};
    }
    @Override protected String[] getArguments(){
        int mode=getIntent().getIntExtra("perf_mode",25);
        boolean reuse=mode>=10&&mode<=12;
        boolean textureReuse=mode==25||(mode>=19&&mode<=24);
        boolean constantReuse=mode==17||mode==18||textureReuse;
        boolean mobile=mode>=13&&mode<=25;
        boolean balanced=mode==6||reuse||mobile;
        boolean deferred=mode==2||balanced||mode==9;
        boolean directFence=balanced||mode==8;
        int split=mode==21?1300:(mode==14||mode==22)?0:(mode==18||mode==20||mode==23)?1024:(mode==12||mobile)?4096:mode==11?256:mode==3?128:mode==4?512:(balanced||mode==9?1024:0);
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
            "--recvx_immutable_uniform_cache="+getIntent().getBooleanExtra("immutable_uniform_cache",false),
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
            "--recvx-mobile-idle="+getIntent().getBooleanExtra("adaptive_idle",true),
            "--recvx-mobile-affinity="+getIntent().getBooleanExtra("gpu_affinity",false)};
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
        data.append("Performance mode index: ").append(getIntent().getIntExtra("perf_mode",25)).append('\n');
        data.append("Requested GPU turbo: ").append(getIntent().getBooleanExtra("gpu_turbo",false)).append('\n');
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
    @Override protected void onCreate(Bundle state){
        super.onCreate(state);
        turboRequested=Build.VERSION.SDK_INT>=29&&getIntent().getBooleanExtra("gpu_turbo",false);
        if(turboRequested)logTurbo("session_start requested=true");
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        if(mLayout==null)return;
        touch=new TouchPad(this);
        touch.setOpacity(getSharedPreferences("controls",0).getInt("opacity",45));
        mLayout.addView(touch,new RelativeLayout.LayoutParams(-1,-1));
        Button toggle=new Button(this);toggle.setText("PAD");toggle.setTextSize(10);
        RelativeLayout.LayoutParams p=new RelativeLayout.LayoutParams(-2,-2);
        p.addRule(RelativeLayout.CENTER_HORIZONTAL);p.addRule(RelativeLayout.ALIGN_PARENT_TOP);
        mLayout.addView(toggle,p);
        if(getIntent().getBooleanExtra("show_fps",true)){
            fps=new TextView(this);
            fps.setText("GAME — FPS  |  PRESENT —");
            fps.setTextSize(11);
            fps.setTextColor(0xfff3d18a);
            fps.setBackgroundColor(0xb0202020);
            fps.setPadding(12,5,12,5);
            fps.setClickable(false);fps.setFocusable(false);
            RelativeLayout.LayoutParams fp=new RelativeLayout.LayoutParams(-2,-2);
            fp.addRule(RelativeLayout.CENTER_HORIZONTAL);
            fp.addRule(RelativeLayout.ALIGN_PARENT_BOTTOM);
            fp.bottomMargin=Math.round(8*getResources().getDisplayMetrics().density);
            mLayout.addView(fps,fp);
        }
        toggle.setOnClickListener(v->{touch.releaseAll();touch.setVisibility(touch.getVisibility()==View.VISIBLE?View.GONE:View.VISIBLE);});
    }
    @Override protected void onResume(){super.onResume();startFps();turboResumed=true;refreshTurbo();}
    @Override public void onWindowFocusChanged(boolean focused){
        super.onWindowFocusChanged(focused);refreshTurbo();
    }
    @Override protected void onPause(){
        turboResumed=false;turboHandler.removeCallbacks(checkTurbo);releaseTurbo("pause");
        stopFps();if(touch!=null)touch.releaseAll();super.onPause();
    }
    @Override protected void onDestroy(){
        turboResumed=false;turboHandler.removeCallbacks(checkTurbo);releaseTurbo("destroy");
        stopFps();if(touch!=null)touch.releaseAll();super.onDestroy();
    }
}
