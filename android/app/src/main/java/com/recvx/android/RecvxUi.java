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
    static final int BG=0xff10141a,PANEL=0xff1b222b,BORDER=0xff343e4b,ACCENT=0xffe7b76a,TEXT=0xfff2f4f7,MUTED=0xffaab5c2;
    private RecvxUi(){}
    static int dp(Context c,int n){return Math.round(n*c.getResources().getDisplayMetrics().density);}
    static GradientDrawable round(Context c,int color,int radius,int stroke){
        GradientDrawable d=new GradientDrawable();d.setColor(color);d.setCornerRadius(dp(c,radius));
        if(stroke!=0)d.setStroke(dp(c,1),stroke);return d;
    }
    static void button(Context c,Button b,boolean primary){
        b.setAllCaps(false);b.setTextSize(13);b.setTypeface(null,Typeface.BOLD);
        b.setTextColor(new ColorStateList(new int[][]{new int[]{-android.R.attr.state_enabled},new int[]{}},new int[]{0xff777777,primary?0xff181510:TEXT}));
        b.setBackgroundTintList(null);
        b.setBackground(new RippleDrawable(ColorStateList.valueOf(0x33ffffff),round(c,primary?ACCENT:PANEL,12,primary?0:BORDER),null));
        b.setPadding(dp(c,14),dp(c,8),dp(c,14),dp(c,8));b.setMinHeight(dp(c,46));b.setMinimumHeight(dp(c,46));
    }
    static void tab(Context c,Button b,boolean selected){
        button(c,b,selected);b.setTextSize(11);b.setPadding(dp(c,2),dp(c,8),dp(c,2),dp(c,8));b.setMinWidth(0);b.setMinimumWidth(0);b.setContentDescription(b.getText()+ (selected?", selected":""));b.setSelected(selected);
    }
    static void styleTree(Context c,View v){
        if(v instanceof CheckBox){
            CheckBox b=(CheckBox)v;b.setTextColor(TEXT);b.setTextSize(14);b.setMinHeight(dp(c,48));
            b.setButtonTintList(new ColorStateList(new int[][]{new int[]{-android.R.attr.state_enabled},new int[]{android.R.attr.state_checked},new int[]{}},new int[]{0xff56585d,ACCENT,0xff9b9da3}));
        }else if(v instanceof Button){button(c,(Button)v,false);}
        else if(v instanceof TextView){TextView t=(TextView)v;if(t.getCurrentTextColor()!=ACCENT && t.getCurrentTextColor()!=TEXT)t.setTextColor(MUTED);t.setLineSpacing(dp(c,2),1f);}
        else if(v instanceof Spinner){v.setBackgroundTintList(ColorStateList.valueOf(ACCENT));v.setMinimumHeight(dp(c,48));}
        else if(v instanceof SeekBar){SeekBar s=(SeekBar)v;s.setProgressTintList(ColorStateList.valueOf(ACCENT));s.setThumbTintList(ColorStateList.valueOf(ACCENT));}
        if(v instanceof ViewGroup){ViewGroup g=(ViewGroup)v;for(int i=0;i<g.getChildCount();i++){View child=g.getChildAt(i);styleTree(c,child);if(g instanceof LinearLayout&&((LinearLayout)g).getOrientation()==LinearLayout.VERTICAL&&child.getLayoutParams() instanceof LinearLayout.LayoutParams){LinearLayout.LayoutParams p=(LinearLayout.LayoutParams)child.getLayoutParams();p.bottomMargin=dp(c,8);child.setLayoutParams(p);}}}
    }
}
