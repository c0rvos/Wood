package app.wood.companion;

import android.app.*;
import android.content.*;
import android.os.Build;
import org.json.*;
import java.util.*;

/** Keep only alarm titles/times and delivery receipts in private app storage.
 * One alarm wakes the receiver, including when the Activity has been closed. */
public final class Reminders extends BroadcastReceiver {
    static final String CHANNEL="wood-reminders";
    static SharedPreferences prefs(Context c){return c.getSharedPreferences("reminders",0);}
    static boolean allowed(Context c){
        NotificationManager nm=c.getSystemService(NotificationManager.class);
        NotificationChannel channel=nm.getNotificationChannel(CHANNEL);
        return prefs(c).getBoolean("enabled",true)&&nm.areNotificationsEnabled()
            &&(channel==null||channel.getImportance()!=NotificationManager.IMPORTANCE_NONE);
    }
    static synchronized void update(Context c,JSONArray entries){
        SharedPreferences data=prefs(c);
        NotificationManager nm=c.getSystemService(NotificationManager.class);
        nm.createNotificationChannel(new NotificationChannel(CHANNEL,"Tasks and calendar",NotificationManager.IMPORTANCE_HIGH));
        AlarmManager am=c.getSystemService(AlarmManager.class);
        PendingIntent receiver=PendingIntent.getBroadcast(c,0,new Intent(c,Reminders.class),PendingIntent.FLAG_IMMUTABLE);
        am.cancel(receiver);
        try{
            if(entries==null)entries=new JSONArray(data.getString("pending","[]"));
            Set<String> old=data.getStringSet("sent",Collections.emptySet()),sent=new HashSet<>();
            long next=Long.MAX_VALUE,now=System.currentTimeMillis();
            boolean enabled=allowed(c);
            for(int i=0;i<entries.length();i++){
                JSONObject row=entries.getJSONObject(i);
                long at=row.getLong("alarm")*1000L;
                String key=row.getString("id")+":"+at;
                if(!enabled)continue;
                if(at>now){next=Math.min(next,at);continue;}
                sent.add(key);
                if(old.contains(key))continue;
                Intent open=new Intent(c,Main.class).setAction("app.wood.REMINDERS")
                    .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP|Intent.FLAG_ACTIVITY_SINGLE_TOP);
                Notification notification=new Notification.Builder(c,CHANNEL)
                    .setContentTitle("WOOD · Reminder").setContentText(row.getString("title"))
                    .setSmallIcon(android.R.drawable.ic_popup_reminder)
                    .setCategory(Notification.CATEGORY_REMINDER).setVisibility(Notification.VISIBILITY_PRIVATE)
                    .setContentIntent(PendingIntent.getActivity(c,0,open,PendingIntent.FLAG_IMMUTABLE))
                    .setAutoCancel(true).build();
                nm.notify(key,1,notification);
            }
            for(String key:old)if(!sent.contains(key))nm.cancel(key,1);
            data.edit().putString("pending",entries.toString()).putStringSet("sent",sent).apply();
            if(next<Long.MAX_VALUE){
                if(Build.VERSION.SDK_INT<31||am.canScheduleExactAlarms())
                    am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP,next,receiver);
                else am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP,next,receiver);
            }
        }catch(JSONException|SecurityException ignored){ /* Reconcile on the next refresh. */ }
    }
    @Override public void onReceive(Context context, Intent intent){update(context,null);}
}
