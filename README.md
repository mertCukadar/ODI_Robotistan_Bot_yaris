# Odi: Your Desk Robot Companion

<img src="images/odi.jpg" alt="Odi, a small desk robot with a smiling face on its screen" width="320">

Odi is a pomodoro desk robot built on the **Arduino UNO Q**. It runs your focus timer, watches the air and light in the room, shows your tasks, frowns when you pick up your phone, and answers voice commands. Simple commands are handled on the robot itself; everything else goes to Claude, which picks the right skill and answers on Odi's screen.

- **Project page:** [Arduino Project Hub](https://projecthub.arduino.cc/gizemderici/odi-your-desk-robot-companion-ff8c7b)
- **Video:** [YouTube](https://youtu.be/_bzmmHNzNNk) (Turkish)

Built for the Arduino UNO Q Türkiye Innovation Project Competition. Odi speaks Turkish, so the on-screen texts, voice commands, code comments and skills are in Turkish.

## What is in this repository

| Folder | Contents |
|---|---|
| `apocal/` | The Arduino App Lab app. `sketch/` runs on the STM32 (screen, face, timer, sensors, Wi-Fi screen). `python/main.py` runs on the Linux side (network API, daily log, break coach). `assets/` is the web control page |
| `board/` | Small Wi-Fi helper service that runs on the board |
| `odi-plugin/` | Claude Code plugin: an MCP server with 13 tools, and 12 skills |
| `odi-plugin/companion/` | PC programs: the Ear (`dinle.py`, speech), the Eye (`gor.py`, camera) and the desktop app (`odi_app.py`) |
| `kasa/` | 3D-printed enclosure: OpenSCAD source, STL files and print notes |
| `deploy.sh` | Copies the app to the board over SSH and starts it |

## Wiring

| Module | Pins on the UNO Q |
|---|---|
| 2.4" SPI TFT (ILI9341) | CS=D10, DC=D9, RST=D8, MOSI=D11, SCK=D13, LED=D5 |
| Touch controller (XPT2046) | T_CS=D4, T_IRQ=D2, T_DIN=D11, T_DO=D12, T_CLK=D13 |
| DHT22 (temperature, humidity) | D3 |
| TEMT6000 (light) | A0 |
| CCS811 (eCO2, TVOC) | SDA, SCL, WAK=GND, ADD=GND |
| Passive buzzer | D6 |

## Getting started

### 1. Robot

1. Wire the modules as above. To print the case, see [`kasa/README.md`](kasa/README.md).
2. Put the `apocal/` app on the UNO Q with Arduino App Lab and run it. If you have SSH access with sudo rights, you can use the script instead:
   ```bash
   ODI_SSH=user@<odi-ip> ./deploy.sh
   ```
3. Optional: to change Wi-Fi from Odi's own screen, install the helper on the board:
   ```bash
   sudo mkdir -p /opt/odi && sudo cp board/odi_net.py /opt/odi/
   sudo cp board/odi-net.service /etc/systemd/system/
   sudo systemctl enable --now odi-net
   ```
4. Open `http://<odi-ip>:7000` in a browser to see the control page.

Odi works as a pomodoro robot at this point, with no computer needed.

### 2. Claude plugin

You need [Claude Code](https://claude.com/claude-code) and Python 3.10+ on a computer in the same network. Run these in the folder of this repository:

```bash
claude plugin marketplace add ./
claude plugin install odi@odi-robot
```

Then ask Claude "Odi'nin durumu ne?" (How is Odi doing?). The plugin finds the robot on the network by itself. No API key is needed. All tools and settings are listed in [`odi-plugin/README.md`](odi-plugin/README.md).

### 3. Eye and Ear (optional)

Ask Claude "Odi'nin göz ve kulağını başlat". The first start downloads about 1 GB of packages and models to `~/.odi`.

The desktop app (Windows) needs a few more packages:

```bash
pip install keyring pystray pillow requests
python odi-plugin/companion/odi_app.py
```

## Privacy and security

- Camera and microphone are processed on your computer with MediaPipe and faster-whisper. No audio or images are sent.
- By default, speech that is not addressed to "Odi" is ignored. Commands the robot does not know, and commands about tasks or streaks, are sent as text to Claude together with the timer state and room readings. Claude can then read Odi's data with the plugin tools.
- If you connected the Plan Defteri planner to your Claude account, voice commands can read your tasks and streaks, add a task, and mark items as done or not done. They cannot delete anything.
- The "Skill'ler" tab of the desktop app reads your recent local Claude Code logs to show which skills were used. It does not send them anywhere.
- The robot's network API on port 7000 has **no password**. Use Odi only on a network you trust and do not open this port to the internet.
- Wi-Fi passwords are typed on the robot's screen and are not written to its logs.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
