idf_component_register(SRCS cabinet.c esp_display.c font8x8.c host.c
 INCLUDE_DIRS . REQUIRES @ENGINE@ esp_psram app_update esp_driver_gpio esp_driver_i2c esp_driver_spi esp_driver_i2s esp_driver_sdmmc sdmmc fatfs esp_timer)
target_compile_definitions(${COMPONENT_LIB} PRIVATE BOARD=BOARD_GENERIC)
target_compile_options(${COMPONENT_LIB} PRIVATE -Wno-error @OPT@)
