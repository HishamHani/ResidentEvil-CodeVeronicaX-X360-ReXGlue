package com.recvx.android;

import android.os.Bundle;
import android.view.*;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.RelativeLayout;
import org.libsdl.app.SDLActivity;

public final class GameActivity extends SDLActivity {
    private TouchPad touch;
    static native void nativeTouchState(int buttons,int lt,int rt,float lx,float ly,float rx,float ry);
    @Override protected String[] getLibraries(){
        return new String[]{"c++_shared","SDL3","rexruntime","recvx"};
    }
    @Override protected String[] getArguments(){
        int mode=getIntent().getIntExtra("perf_mode",0);
        return new String[]{"--log_level=info", "--recvx_short_gpu_poll="+(mode>0?"true":"false"),
            "--vulkan_submit_on_primary_buffer_end="+(mode==2?"false":"true")};
    }
    @Override protected void onCreate(Bundle state){
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        if(mLayout==null)return;
        touch=new TouchPad(this);
        touch.setOpacity(getSharedPreferences("controls",0).getInt("opacity",45));
        mLayout.addView(touch,new RelativeLayout.LayoutParams(-1,-1));
        Button toggle=new Button(this);toggle.setText("PAD");toggle.setTextSize(10);
        RelativeLayout.LayoutParams p=new RelativeLayout.LayoutParams(-2,-2);
        p.addRule(RelativeLayout.CENTER_HORIZONTAL);p.addRule(RelativeLayout.ALIGN_PARENT_TOP);
        mLayout.addView(toggle,p);
        toggle.setOnClickListener(v->{touch.releaseAll();touch.setVisibility(touch.getVisibility()==View.VISIBLE?View.GONE:View.VISIBLE);});
    }
    @Override protected void onPause(){if(touch!=null)touch.releaseAll();super.onPause();}
    @Override protected void onDestroy(){if(touch!=null)touch.releaseAll();super.onDestroy();}
}
