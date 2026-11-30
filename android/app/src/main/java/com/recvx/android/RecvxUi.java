package com.recvx.android;

import android.content.Context;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.view.View;
import android.view.ViewGroup;
import android.widget.*;

final class RecvxUi {
    private RecvxUi(){}
    static int dp(Context c,int n){return Math.round(n*c.getResources().getDisplayMetrics().density);}
    static GradientDrawable round(Context c,int color,int radius,int stroke){
        GradientDrawable d=new GradientDrawable();d.setColor(color);d.setCornerRadius(dp(c,radius));
        if(stroke!=0)d.setStroke(dp(c,1),stroke);return d;
    }
    static void button(Context c,Button b,boolean primary){
        b.setAllCaps(false);b.setTextSize(13);b.setTypeface(null,Typeface.BOLD);
        b.setTextColor(new ColorStateList(new int[][]{new int[]{-android.R.attr.state_enabled},new int[]{}},new int[]{0xff777777,primary?0xff181510:0xffe5dfd2}));
        b.setBackgroundTintList(null);
        b.setBackground(new RippleDrawable(ColorStateList.valueOf(0x33ffffff),round(c,primary?0xffd4ae65:0xff272a2e,12,primary?0:0xff414247),null));
        b.setPadding(dp(c,14),dp(c,8),dp(c,14),dp(c,8));b.setMinHeight(dp(c,46));b.setMinimumHeight(dp(c,46));
    }
    static void styleTree(Context c,View v){
        if(v instanceof CheckBox){
            CheckBox b=(CheckBox)v;b.setTextColor(0xffeeeae2);b.setTextSize(14);b.setMinHeight(dp(c,48));
            b.setButtonTintList(new ColorStateList(new int[][]{new int[]{-android.R.attr.state_enabled},new int[]{android.R.attr.state_checked},new int[]{}},new int[]{0xff56585d,0xffd4ae65,0xff9b9da3}));
        }else if(v instanceof Button){button(c,(Button)v,false);}
        else if(v instanceof Spinner){v.setBackgroundTintList(ColorStateList.valueOf(0xffd4ae65));v.setMinimumHeight(dp(c,48));}
        else if(v instanceof SeekBar){SeekBar s=(SeekBar)v;s.setProgressTintList(ColorStateList.valueOf(0xffd4ae65));s.setThumbTintList(ColorStateList.valueOf(0xffd4ae65));}
        if(v instanceof ViewGroup){ViewGroup g=(ViewGroup)v;for(int i=0;i<g.getChildCount();i++){View child=g.getChildAt(i);styleTree(c,child);if(g instanceof LinearLayout&&((LinearLayout)g).getOrientation()==LinearLayout.VERTICAL&&child.getLayoutParams() instanceof LinearLayout.LayoutParams){LinearLayout.LayoutParams p=(LinearLayout.LayoutParams)child.getLayoutParams();p.bottomMargin=dp(c,8);child.setLayoutParams(p);}}}
    }
}
