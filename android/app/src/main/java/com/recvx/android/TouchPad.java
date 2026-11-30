package com.recvx.android;

import android.content.Context;
import android.graphics.*;
import android.util.SparseArray;
import android.view.MotionEvent;
import android.view.View;
import java.util.ArrayList;

/** Original basic Xbox-style overlay; PES port used as an architectural reference. */
final class TouchPad extends View {
    private static final int LS=100,RS=101,LT=102,RT=103;
    private final Paint p=new Paint(Paint.ANTI_ALIAS_FLAG);
    private final ArrayList<Control> controls=new ArrayList<>();
    private final SparseArray<Finger> fingers=new SparseArray<>();
    private int opacity=45, globalScale=100;
    private final android.content.SharedPreferences prefs;
    private boolean editing;
    private Control selected;
    private int editPointer=-1;
    private float dragX,dragY;
    private Runnable selectionChanged;
    private static final class Control {
        final int id; final String label; final float defaultX,defaultY,baseR;
        float x,y,r,nx,ny; int scale;
        Control(int id,String label,float nx,float ny,float baseR){this.id=id;this.label=label;this.defaultX=nx;this.defaultY=ny;this.baseR=baseR;this.nx=nx;this.ny=ny;this.scale=100;}
    }
    private static final class Finger {
        final Control c; float x,y;
        Finger(Control c,float x,float y){this.c=c;this.x=x;this.y=y;}
    }
    TouchPad(Context c){super(c);prefs=c.getSharedPreferences("controls",0);globalScale=clamp(prefs.getInt("global_scale",100),60,150);setFocusable(false);setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);}
    private static int clamp(int v,int lo,int hi){return Math.max(lo,Math.min(hi,v));}
    private static float finite(float v,float fallback){return Float.isFinite(v)?v:fallback;}
    private void place(Control c){
        c.r=Math.min(c.baseR*globalScale/100f*c.scale/100f,Math.min(getWidth(),getHeight())*.45f);
        c.x=Math.max(c.r,Math.min(getWidth()-c.r,c.nx*getWidth()));
        c.y=Math.max(c.r,Math.min(getHeight()-c.r,c.ny*getHeight()));
    }
    int getGlobalScale(){return globalScale;}
    int getOpacity(){return opacity;}
    void setGlobalScale(int v){releaseAll();globalScale=clamp(v,60,150);prefs.edit().putInt("global_scale",globalScale).apply();for(Control c:controls)place(c);invalidate();}
    void persistOpacity(int v){setOpacity(v);prefs.edit().putInt("opacity",opacity).apply();}
    void setEditing(boolean value){releaseAll();editing=value;selected=null;editPointer=-1;invalidate();}
    boolean isEditing(){return editing;}
    String selectedLabel(){return selected==null?"Select a button":selected.label;}
    int selectedScale(){return selected==null?100:selected.scale;}
    void setSelectedScale(int value){if(selected==null)return;selected.scale=clamp(value,60,150);place(selected);save(selected);invalidate();}
    void setSelectionChanged(Runnable cb){selectionChanged=cb;}
    private void save(Control c){prefs.edit().putFloat("x_"+c.id,c.nx).putFloat("y_"+c.id,c.ny).putInt("scale_"+c.id,c.scale).apply();}
    void resetLayout(){
        releaseAll();globalScale=100;opacity=45;
        android.content.SharedPreferences.Editor e=prefs.edit().putInt("global_scale",100).putInt("opacity",45);
        for(Control c:controls){e.remove("x_"+c.id).remove("y_"+c.id).remove("scale_"+c.id);c.nx=c.defaultX;c.ny=c.defaultY;c.scale=100;place(c);}e.apply();invalidate();if(selectionChanged!=null)selectionChanged.run();
    }
    void setOpacity(int v){opacity=Math.max(0,Math.min(80,v));invalidate();}
    @Override protected void onSizeChanged(int w,int h,int oldw,int oldh){
        releaseAll();selected=null;editPointer=-1;controls.clear();
        float u=Math.min(h,w*.60f);
        add(LS,"L",.13f,.70f,.14f*u);add(RS,"R",.73f,.78f,.10f*u);
        add(0,"A",.89f,.76f,.074f*u);add(1,"B",.95f,.61f,.074f*u);
        add(2,"X",.83f,.61f,.074f*u);add(3,"Y",.89f,.46f,.074f*u);
        add(11,"↑",.26f,.50f,.057f*u);add(12,"↓",.26f,.74f,.057f*u);
        add(13,"←",.21f,.62f,.057f*u);add(14,"→",.31f,.62f,.057f*u);
        add(9,"LB",.10f,.24f,.068f*u);add(10,"RB",.90f,.24f,.068f*u);
        add(LT,"LT",.10f,.09f,.066f*u);add(RT,"RT",.90f,.09f,.066f*u);
        add(7,"L3",.29f,.88f,.05f*u);add(8,"R3",.63f,.88f,.05f*u);
        add(4,"BACK",.42f,.12f,.052f*u);add(6,"START",.58f,.12f,.052f*u);
    }
    private void add(int id,String label,float x,float y,float r){Control c=new Control(id,label,x,y,r);c.nx=finite(prefs.getFloat("x_"+id,x),x);c.ny=finite(prefs.getFloat("y_"+id,y),y);c.scale=clamp(prefs.getInt("scale_"+id,100),60,150);place(c);controls.add(c);}
    private boolean editTouch(MotionEvent e){
        int action=e.getActionMasked(),i=e.getActionIndex();
        if(action==MotionEvent.ACTION_DOWN){
            selected=hit(e.getX(i),e.getY(i));editPointer=selected==null?-1:e.getPointerId(i);
            if(selected!=null){dragX=e.getX(i)-selected.x;dragY=e.getY(i)-selected.y;}
            if(selectionChanged!=null)selectionChanged.run();
        }else if(action==MotionEvent.ACTION_MOVE&&selected!=null&&editPointer>=0){
            int n=e.findPointerIndex(editPointer);
            if(n>=0&&getWidth()>0&&getHeight()>0){selected.nx=(e.getX(n)-dragX)/getWidth();selected.ny=(e.getY(n)-dragY)/getHeight();place(selected);selected.nx=selected.x/getWidth();selected.ny=selected.y/getHeight();}
        }else if(action==MotionEvent.ACTION_CANCEL||((action==MotionEvent.ACTION_UP||action==MotionEvent.ACTION_POINTER_UP)&&e.getPointerId(i)==editPointer)){
            if(selected!=null)save(selected);editPointer=-1;
        }
        invalidate();return true;
    }
    private Control hit(float x,float y){
        Control best=null;double d0=Double.MAX_VALUE;
        for(Control c:controls){double d=Math.hypot(x-c.x,y-c.y);if(d<=c.r*1.12&&d<d0){best=c;d0=d;}}
        return best;
    }
    @Override public boolean onTouchEvent(MotionEvent e){
        if(editing)return editTouch(e);
        int action=e.getActionMasked(),i=e.getActionIndex();
        if(action==MotionEvent.ACTION_DOWN||action==MotionEvent.ACTION_POINTER_DOWN){
            Control c=hit(e.getX(i),e.getY(i));
            if(c==null && action==MotionEvent.ACTION_DOWN)return false;
            if(c!=null)fingers.put(e.getPointerId(i),new Finger(c,e.getX(i),e.getY(i)));
        }else if(action==MotionEvent.ACTION_MOVE){
            for(int n=0;n<e.getPointerCount();n++){Finger f=fingers.get(e.getPointerId(n));if(f!=null){f.x=e.getX(n);f.y=e.getY(n);}}
        }else if(action==MotionEvent.ACTION_UP||action==MotionEvent.ACTION_POINTER_UP){
            fingers.remove(e.getPointerId(i));
        }else if(action==MotionEvent.ACTION_CANCEL){releaseAll();return true;}
        push();invalidate();return true;
    }
    private static float[] axis(Finger f){
        float x=(f.x-f.c.x)/f.c.r,y=(f.y-f.c.y)/f.c.r;
        float d=(float)Math.hypot(x,y);
        if(d<.08f)return new float[]{0,0};
        float m=Math.min(1f,(d-.08f)/.92f)/d;return new float[]{x*m,y*m};
    }
    private void push(){
        int bits=0,lt=0,rt=0;float lx=0,ly=0,rx=0,ry=0;
        for(int i=0;i<fingers.size();i++){
            Finger f=fingers.valueAt(i);int id=f.c.id;
            if(id==LS){float[] a=axis(f);lx=a[0];ly=a[1];}
            else if(id==RS){float[] a=axis(f);rx=a[0];ry=a[1];}
            else if(id==LT)lt=255;else if(id==RT)rt=255;else bits|=1<<id;
        }
        try{GameActivity.nativeTouchState(bits,lt,rt,lx,ly,rx,ry);}catch(UnsatisfiedLinkError ignored){}
    }
    void releaseAll(){fingers.clear();push();invalidate();}
    @Override protected void onDraw(Canvas canvas){
        int a=(int)(255*(.15f+opacity/100f));
        for(Control c:controls){
            Finger active=null;for(int i=0;i<fingers.size();i++)if(fingers.valueAt(i).c==c){active=fingers.valueAt(i);break;}
            p.setStyle(Paint.Style.FILL);p.setColor(Color.argb(a,30,32,35));canvas.drawCircle(c.x,c.y,c.r,p);
            p.setStyle(Paint.Style.STROKE);p.setStrokeWidth(Math.max(2,c.r*.045f));p.setColor(Color.argb(active==null&&!(editing&&selected==c)?a:240,224,190,114));canvas.drawCircle(c.x,c.y,c.r,p);
            p.setStyle(Paint.Style.FILL);p.setColor(Color.argb(Math.min(255,a+70),235,235,235));
            p.setTextAlign(Paint.Align.CENTER);p.setTextSize(c.r*(c.label.length()>2?.43f:.72f));
            canvas.drawText(c.label,c.x,c.y-(p.ascent()+p.descent())/2,p);
            if((c.id==LS||c.id==RS)&&active!=null){float[] v=axis(active);canvas.drawCircle(c.x+v[0]*c.r*.63f,c.y+v[1]*c.r*.63f,c.r*.30f,p);}
        }
    }
}
