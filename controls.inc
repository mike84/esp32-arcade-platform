static uint16_t pressed;
static uint32_t weaponUntil;
static void readCabinet(void *arg){
    uint16_t last=0,raw=0;
    uint32_t held=0;
    bool modifier=false;
    for(;;){
        vTaskDelay(pdMS_TO_TICKS(8));
        uint8_t b[2];
        if(!sampleButtons(b)){pulls();continue;}
        uint16_t k=~(b[0]|b[1]<<8)&2047;
        if(k!=raw){raw=k;continue;}
        uint32_t now=esp_timer_get_time()/1000;
        if((k&~last)&4){vol=(vol+1)%4;gain();volumeUntil=now+1200;}
        if((k&~last)&1){held=now;modifier=false;}
        if(k&1){
            if(k&~1){held=now;modifier=true;}
            if(now-held>=3000){esp_restart();}
        }else if((last&1)&&!modifier)__atomic_store_n(&weaponUntil,now+125,__ATOMIC_RELEASE);
        __atomic_store_n(&pressed,k,__ATOMIC_RELEASE);
        last=k;
    }
}
uint16_t cabinetKeys(void){
    uint16_t k=__atomic_load_n(&pressed,__ATOMIC_ACQUIRE);
    if((int32_t)(__atomic_load_n(&weaponUntil,__ATOMIC_ACQUIRE)-(uint32_t)(esp_timer_get_time()/1000))>0) k|=2048;
    return k;
}
void boardBacklightOn(void){boardBacklight(true);}
bool boardWakeButtonPressed(void){return false;}
void touchInit(void){}
void touchHideOverlay(void){}
void touchGetStick(float*x,float*y){*x=*y=0;}
void touchTakeLook(float*x,float*y){*x=*y=0;}
void cabinetStart(void){
    if(xTaskCreatePinnedToCore(readCabinet,"buttons",4096,NULL,8,NULL,0)!=pdPASS)abort();
}
