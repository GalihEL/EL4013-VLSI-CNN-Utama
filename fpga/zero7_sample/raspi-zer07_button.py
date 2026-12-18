from gpiozero import OutputDevice, Button, LED
import time

fpga_signal = OutputDevice(27) 

button = Button(4, pull_up=True) 

# まとめ関数を作成
def on_button_pressed():
    fpga_signal.on()

def on_button_released():
    fpga_signal.off()

button.when_pressed = on_button_pressed
button.when_released = on_button_released

print("FPGAへ信号を送る準備完了。ボタンを押してください...")

# ループで監視する場合は、CPUがフリーズしないように少し休ませる
while True:
    print(f"Button state: {button.is_pressed}")
    time.sleep(0.5)