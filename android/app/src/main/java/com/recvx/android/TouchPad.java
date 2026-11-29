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
    private int opacity=45;
    private static final class Control {
        final int id; final String label; final float x,y,r;
        Control(int id,String label,float x,float y,float r){this.id=id;this.label=label;this.x=x;this.y=y;this.r=r;}
    }
    private static final class Finger {
        final Control c; float x,y;
        Finger(Control c,float x,float y){this.c=c;this.x=x;this.y=y;}
    }
    TouchPad(Context c){super(c);setFocusable(false);setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);}
    void setOpacity(int v){opacity=Math.max(0,Math.min(80,v));invalidate();}
    @Override protected void onSizeChanged(int w,int h,int oldw,int oldh){
        releaseAll();controls.clear();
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
    private void add(int id,String label,float x,float y,float r){controls.add(new Control(id,label,x*getWidth(),y*getHeight(),r));}
    private Control hit(float x,float y){
        Control best=null;double d0=Double.MAX_VALUE;
        for(Control c:controls){double d=Math.hypot(x-c.x,y-c.y);if(d<=c.r*1.12&&d<d0){best=c;d0=d;}}
        return best;
    }
    @Override public boolean onTouchEvent(MotionEvent e){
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
            p.setStyle(Paint.Style.STROKE);p.setStrokeWidth(Math.max(2,c.r*.045f));p.setColor(Color.argb(active==null?a:240,224,190,114));canvas.drawCircle(c.x,c.y,c.r,p);
            p.setStyle(Paint.Style.FILL);p.setColor(Color.argb(Math.min(255,a+70),235,235,235));
            p.setTextAlign(Paint.Align.CENTER);p.setTextSize(c.r*(c.label.length()>2?.43f:.72f));
            canvas.drawText(c.label,c.x,c.y-(p.ascent()+p.descent())/2,p);
            if((c.id==LS||c.id==RS)&&active!=null){float[] v=axis(active);canvas.drawCircle(c.x+v[0]*c.r*.63f,c.y+v[1]*c.r*.63f,c.r*.30f,p);}
        }
    }
}
