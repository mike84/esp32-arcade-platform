#include "font8x8.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "esp_timer.h"
#include "esp_system.h"
#include "esp_log.h"


static volatile int vol = 1;
static volatile uint32_t volumeUntil;

#if ARCADE_CODEC
static i2c_master_bus_handle_t bus;
static i2c_master_dev_handle_t codec, pad;
static volatile bool codecReady;

static i2c_master_dev_handle_t attach(uint8_t addr)
{
    i2c_device_config_t cfg = {.device_address=addr, .scl_speed_hz=100000};
    i2c_master_dev_handle_t dev;
    ESP_ERROR_CHECK(i2c_master_bus_add_device(bus,&cfg,&dev));
    return dev;
}
static void pulls(void)
{
    uint8_t data[]={0x0c,255,255};
    i2c_master_transmit(pad,data,sizeof data,30);
}
void boardInit(void)
{
    gpio_set_direction(ARCADE_AMP,GPIO_MODE_OUTPUT);
    gpio_set_level(ARCADE_AMP,1);
    gpio_set_direction(PIN_TFT_BACKLIGHT,GPIO_MODE_OUTPUT);
    i2c_master_bus_config_t cfg={.i2c_port=0,.sda_io_num=PIN_I2C_SDA,.scl_io_num=PIN_I2C_SCL,
        .clk_source=I2C_CLK_SRC_DEFAULT,.glitch_ignore_cnt=7,.flags.enable_internal_pullup=1};
    ESP_ERROR_CHECK(i2c_new_master_bus(&cfg,&bus));
    pad=attach(ARCADE_PAD);
    codec=attach(0x18);
    pulls();
}
void boardBacklight(bool on){gpio_set_level(PIN_TFT_BACKLIGHT,on);}
static void gain(void)
{
    static const uint8_t gains[]={0,0x8f,0x9f,0xbf};
    uint8_t cmd[]={0x32,gains[vol]};
    if (codecReady && i2c_master_transmit(codec,cmd,2,30)==ESP_OK)
        gpio_set_level(ARCADE_AMP,vol==0);
}
void boardAudioCodecInit(void)
{
    static const uint8_t regs[][2]= /*REGISTERS*/
    for(int i=0;i<sizeof(regs)/2;i++){
        if(i2c_master_transmit(codec,regs[i],2,50)!=ESP_OK){
            ESP_LOGE("audio","ES8311 init error");
            return;
        }
    }
    codecReady=true;
    gain();
}
static bool sampleButtons(uint8_t *b){
    uint8_t reg=0x12;
    return i2c_master_transmit_receive(pad,&reg,1,b,2,30)==ESP_OK;
}
#else
static const int pins[11]=ARCADE_BUTTONS;
static void pulls(void){}
static void gain(void){}
void boardAudioCodecInit(void){}
void boardBacklight(bool on){gpio_set_level(PIN_TFT_BACKLIGHT,on);}
void boardInit(void){
    gpio_set_direction(PIN_TFT_BACKLIGHT,GPIO_MODE_OUTPUT);
    for(int i=0;i<11;i++){
        gpio_reset_pin(pins[i]);
        gpio_set_direction(pins[i],GPIO_MODE_INPUT);
        gpio_set_pull_mode(pins[i],GPIO_PULLUP_ONLY);
    }
}
static bool sampleButtons(uint8_t *b){
    b[0]=b[1]=0;
    for(int i=0;i<11;++i)b[i/8]|=gpio_get_level(pins[i])<<(i%8);
    return true;
}
#endif

void arcadeScale(int16_t *data, size_t bytes){
#if !ARCADE_CODEC
    static const int levels[]={0,1,3,8};
    int scale=levels[vol];
    for(size_t i=0;i<bytes/sizeof(*data);++i)data[i]=(data[i]*scale)/8;
#endif
}

bool touchOverlayVisible(void){
    return (int32_t)(volumeUntil-(uint32_t)(esp_timer_get_time()/1000))>0;
}
void touchDrawOverlay(uint16_t *line,int y){
    if(y<8 || y>=32)return;
    static const char *labels[]={"VOL OFF ","VOL 33% ","VOL 67% ","VOL 100%"};
    const char *s=labels[vol];
    for(int x=88;x<232;x++){
        bool lit=x>=96 && x<224 && y>=12 && y<28 &&
            (font8x8_basic[(int)s[(x-96)/16]][(y-12)/2] & (1<<((x/2)&7)));
        line[x]=lit?0xffff:0;
    }
}
