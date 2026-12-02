# 免觸碰手勢反應遊戲

用 AMB82-MINI 和 HC-SR04 把手掌到感測器的距離變成遊戲輸入。Arduino 序列監控視窗會顯示題目、即時距離、每回合結果與總分。每局五題，預設每題三秒，手掌在任一有效區停穩至少 500 毫秒才提交答案。

## 材料與接線

- AMB82-MINI、標準 5 V HC-SR04、可傳輸資料的 USB 線。
- 麵包板、杜邦線、1 kΩ 與 2 kΩ 電阻各一顆、尺。可用紙膠帶在桌上標示區域。

先拔除 USB，再依板上印字接線。HC-SR04 的 Echo 約為 5 V，經分壓後約為 3.3 V，再接到 AMB82-MINI 的 GPIO。

| HC-SR04 | AMB82-MINI |
| --- | --- |
| VCC | USB 供電的 5 V 腳位（V_USB） |
| GND | GND，與分壓器共地 |
| Trig | 板上數字 2（PF7） |
| Echo | 經 1 kΩ 電阻接分壓節點。節點接板上數字 1（PF6），並經 2 kΩ 電阻接 GND |

```text
Echo ── 1 kΩ ──●──── AMB82-MINI 1（PF6）
                │
              2 kΩ
                │
              共用 GND
```

## 上傳到開發板

1. 在 Arduino IDE 開啟「檔案 → 偏好設定」，將下列網址加入「額外的開發板管理員網址」。

   ```text
   https://github.com/Ameba-AIoT/ameba-arduino-pro2/raw/main/Arduino_package/package_realtek_amebapro2_index.json
   ```

2. 從開發板管理員搜尋並安裝 **Realtek Ameba Boards**。本專案使用 4.0.9-build20250805 進行編譯驗證，該版本的板名為 **AMB82-MINI**。若安裝的版本分列 V1 與 V2，選和手邊硬體相同的版本。
3. 開啟 [GestureReactionGame.ino](GestureReactionGame/GestureReactionGame.ino)，將 USB 資料線插入板上標有 **CH340** 的插孔，並選擇對應 COM 埠。按「驗證」檢查編譯。
4. 手動燒錄時，按住 UART_DOWNLOAD，按一下 RESET 後放開，最後放開 UART_DOWNLOAD。接著在 IDE 按「上傳」。支援且已啟用 Auto Flash Mode 的板子可直接上傳。
5. 上傳完成後按一次 RESET。開啟「序列監控視窗」，鮑率選 **115200**。送出 `h` 確認可看到指令選單。使用開發板套件內建 Arduino API，無須另外安裝感測器函式庫。

編譯驗證可用 Arduino CLI 重現。

```powershell
arduino-cli compile --fqbn realtek:AmebaPro2:Ameba_AMB82-MINI ./GestureReactionGame
```

已用 Realtek AmebaPro2 4.0.9-build20250805 編譯並產生韌體。驗證使用純英文暫存路徑。若 Windows 顯示 `locale::facet::_S_create_c_locale name not valid`，把內層的 `GestureReactionGame` 資料夾複製到純英文路徑，例如 `C:\Arduino\GestureReactionGame`，再開啟其中的 .ino 編譯。

## 先量距離，再開始玩

1. 感測器平放、朝桌面前方，讓前方至少 48 cm 沒有固定物。從感測器前端沿正前方量距離，標記 **12、24、39 cm**。
2. 送出 `m` 進入測距模式。用平整硬紙板對著感測器，再換成掌心，依序在三個標記位置讀取 `raw_cm` 和 `median_cm`。連續三筆有效量測後才會顯示中位數。沒有回波時原始值顯示 `--`。
3. 送出 `s` 開始。先移開手，程式確認前方清空後才出題。看到目標後將掌心對準感測器，放在指定區間直到顯示結果。移開手以開始下一題。每題可獨立抽到相同目標。

| 畫面 | 有效區間 | 建議手掌位置 |
| --- | --- | --- |
| NEAR | 8 cm ≤ 距離 < 16 cm | 12 cm |
| MID | 20 cm ≤ 距離 < 28 cm | 24 cm |
| FAR | 34 cm ≤ 距離 < 44 cm | 39 cm |

區間之間留有空隙。移手經過另一區時繼續移動，停在錯誤區達判定時間會先提交該區。

| 指令或結果 | 意義 |
| --- | --- |
| `m` / `s` / `q` / `h` | 測距（也會結束當局）／開始／停止／說明 |
| `t` | 在局外切換 500 ms 停留與不另加停留兩種模式。兩種都保留三筆中位數與當前讀值核對 |
| `HIT` / `WRONG` / `TIMEOUT` | 答對得 1 分／答錯 0 分／超時 0 分 |
| `confirmation_ms` | 出題至判定的時間，包含取樣、濾波與規則要求的停留時間。局末只平均答對回合 |

如果量測不穩，先在 12、24、39 cm 以硬紙板檢查讀值，再用掌心對準探頭。持續顯示 `--` 時檢查共地、Trig／Echo 腳位與分壓接點。若桌面配置影響讀值，可根據實測修改程式的 `LOWER_CM`、`UPPER_CM` 與 `CLEAR_CM`，並維持三區互斥、清空距離高於 FAR 上界。未重新上傳前可先從序列輸出驗證接線。

### 改用獨立序列視窗

關閉 Arduino IDE 的「序列監控視窗」分頁，雙擊 [SerialMonitor.pyw](SerialMonitor.pyw) 開啟獨立視窗。若檔案沒有關聯到 Python，可在本資料夾執行 `python .\SerialMonitor.pyw`。視窗使用 Python 的 Tkinter 和 pyserial。先在本資料夾執行 `python -m pip install -r requirements.txt` 安裝 pyserial。已用 Python 3.11 驗證。

選取板子的 COM 埠並按「連線」，再按「測距」或「開始遊戲」。視窗上方的題卡會以大字顯示近、中、遠目標，以及距離範圍與作答時間。距離只更新「最新距離」一行，完整的出題與得分紀錄保留在「遊戲事件」。按「暫停畫面」可固定文字，恢復時會顯示最新題卡、距離與暫停期間收到的最近 300 筆事件。重新燒錄前，請先按「中斷」釋放 COM 埠。

## 實機驗證與展示

以感測器前端為起點拉開捲尺，將手掌放在不同刻度處，對照程式顯示的距離。重複量測時，讀值與捲尺刻度相符。兩局遊戲分別驗證五題全對，以及答錯與超時的處理。

[觀看實作展示影片](https://youtu.be/dPzEb7xje2Y)

## 參考資料

- [Realtek AMB82-MINI Arduino 入門與腳位表](https://ameba-doc-arduino-sdk.readthedocs-hosted.com/en/latest/ameba_pro2/amb82-mini/Getting_Started/Getting%20Started%20with%20Ameba.html)
- [Realtek HC-SR04 接線與分壓範例](https://ameba-doc-arduino-sdk.readthedocs-hosted.com/en/latest/ameba_pro2/amb82-mini/Example_Guides/GPIO/Measure%20Distance%20HCSR04%20Ultrasonic.html)
- [ElecFreaks HC-SR04 資料表](https://cdn.sparkfun.com/datasheets/Sensors/Proximity/HCSR04.pdf)
