import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace as NS

import jinja2
import yaml
from PIL import Image, ImageDraw
from scripts.dither import convert

template = yaml.safe_load(open("examples/automation.yaml"))["actions"][0]["data"]["picture"]
for vals in ("23.6 56.2", "-40.0 100.0", "125.0 0.0"):
    frame = jinja2.Template(template).render(
        now=lambda: datetime(2026, 12, 18, 16, 35),
        trigger=NS(to_state=NS(state=vals + " abc")),
    )
    assert frame.startswith("BWR1;") and frame.endswith(";")
    image = Image.new("RGB", (400, 300), "white")
    draw = ImageDraw.Draw(image)
    for item in frame.split(";")[1:-1]:
        *args, bits = item.split(",")
        x, y, w, h, c = map(int, args)
        assert (
            0 <= x
            and x + len(bits) * w <= 400
            and 0 <= y
            and y + h <= 300
            and set(bits) <= {"0", "1"}
        )
        for b in bits:
            if b == "1":
                draw.rectangle((x, y, x + w - 1, y + h - 1), fill=["white", "black", "red"][c])
            x += w
    print(vals, len(frame))
    if vals.startswith("23"):
        image.save("preview.png")

with Image.open("preview.png") as original:
    preview, data = convert(original)
    assert preview.tobytes() == original.tobytes()
    assert len(data) == 30000
    for i, rgb in enumerate(original.get_flattened_data()):
        mask = 128 >> (i % 8)
        assert bool(data[i // 8] & mask) == (rgb != (0, 0, 0))
        assert bool(data[15000 + i // 8] & mask) == (rgb == (255, 0, 0))
print("120000 pixels OK")

# Compile the actual packet parser on the host, then compare both planes.


class Config(yaml.SafeLoader):
    pass


Config.add_constructor("!secret", lambda loader, node: None)
Config.add_constructor("!lambda", lambda loader, node: node.value)
config = yaml.load(Path("firmware/e-paper-42.yaml").read_text(), Loader=Config)
parser = config["api"]["actions"][0]["then"][0]["lambda"]
program = (
    """
#include <vector>
#include <string>
#include <cstring>
#include <cstdio>
#include <iostream>
#include <cstdint>
#include <algorithm>
#define id(x) x
std::vector<uint8_t> frame;
bool ready=false,allow_sleep=true,tagged_frame=false;
int next_block=0;
void decode(std::string picture){
"""
    + parser
    + """
}
int main() {
    std::string input;
    std::getline(std::cin,input);
    decode(input);
    if (!ready) return 1;
    fwrite(frame.data(),1,frame.size(),stdout);
}
"""
)
with tempfile.TemporaryDirectory() as folder:
    exe = Path(folder) / "unpack"
    subprocess.run(
        ["c++", "-std=c++17", "-x", "c++", "-", "-o", exe],
        input=program.encode(),
        check=True,
    )
    packet = jinja2.Template(template).render(
        now=lambda: datetime(2026, 12, 18, 16, 35),
        trigger=NS(to_state=NS(state="23.6 56.2 abc")),
    )
    assert subprocess.check_output([exe], input=packet.encode()) == data
    for bad in ("", packet[:-1], "BWR1;399,0,2,1,1,1;", "BWR1;0,0,1,1,2,x;"):
        assert subprocess.run([exe], input=bad.encode(), capture_output=True).returncode == 1
print("Firmware parser OK")

bitmap = config["api"]["actions"][1]["then"][0]["lambda"]
harness = (
    program.split("int main()")[0]
    + """
struct Sample {
    std::string state="20.0 55.0 v2-1234abcd";
    bool has_state() const {return true;}
} sample;
bool sample_only=false;
uint32_t first_reply_ms=0;
uint32_t millis(){return 123;}
void receive(int block, std::string pixels){
"""
    + bitmap
    + """
}
int main(){
    auto body=std::string(2000,'a');
    auto tagged="v2-1234abcd:"+body;
    receive(0,"v2-00000000:"+body);
    if(next_block!=0) return 1;
    receive(0,tagged);
    receive(1,body);
    receive(1,"v2-00000000:"+body);
    if(next_block!=1) return 2;
    for(int i=1;i<30;i++)receive(i,tagged);
    if(!ready || frame[29999]!=0xaa) return 3;
    ready=false;
    for(int i=0;i<30;i++)receive(i,body);
    if(!ready || tagged_frame) return 4;
    ready=false;next_block=0;
    receive(-1,"old");
    if(sample_only) return 5;
    receive(-1,sample.state);
    return sample_only ? 0 : 6;
}
"""
)
with tempfile.TemporaryDirectory() as folder:
    exe = Path(folder) / "bitmap"
    subprocess.run(
        ["c++", "-std=c++17", "-x", "c++", "-", "-o", exe], input=harness.encode(), check=True
    )
    subprocess.run([exe], check=True)
print("Tagged and legacy bitmap actions OK")

# Exercise the actual panel writer. Capture each byte on rising clock edges.
scripts = {item["id"]: item["then"] for item in config["script"]}
writer = scripts["panel_io"][0]["lambda"]
show = scripts["show_frame"]
transfer = next(item["if"]["then"] for item in show if "if" in item)
phases = []
for step in transfer:
    if "repeat" in step:
        loop = step["repeat"]
        action, pause = loop["then"]
        assert pause == {"delay": "1ms"}
        expression = action["script.execute"]["phase"]
        assert expression in ("return 10 + iteration;", "return 20 + iteration;")
        phases.extend(int(expression.split()[1]) + i for i in range(loop["count"]))
    elif step.get("script.execute", {}).get("id") == "panel_io":
        phases.append(step["script.execute"]["phase"])
assert phases == [2, *range(10, 20), 5, *range(20, 30), 6]
assert "delay(" not in writer
assert [s["delay"] for s in show if "delay" in s][:3] == ["200ms"] * 3
capture = (
    """
#include <cassert>
#include <vector>
#include <cstdint>
#define id(x) x
constexpr int GPIO_NUM_0=0, GPIO_NUM_12=12, GPIO_NUM_17=17, GPIO_NUM_18=18,
              GPIO_NUM_19=19, GPIO_NUM_32=32;
constexpr int GPIO_MODE_INPUT=0, GPIO_MODE_OUTPUT=1, GPIO_FLOATING=2;
void gpio_set_direction(int,int){}
void gpio_set_pull_mode(int,int){}
int gpio_get_level(int){return 1;}
void gpio_reset_pin(int){}
std::vector<uint8_t> frame(30000);
std::vector<int> wire;
int pins[33]={}, value=0, bits=0;
void gpio_set_level(int pin,int state){
    pins[pin]=state;
    if(pin==18 && state && !pins[12]){
        value=(value<<1)|pins[19];
        ++bits;
    }
    if(pin==12 && state){
        assert(bits==8);
        wire.push_back(value+256*pins[0]);
        bits=value=0;
    }
}
void write_phase(int phase){
"""
    + writer
    + """
}
int main(){
    for(int i=0;i<30000;++i) frame[i]=(i*31+i/256)&255;
    for(int phase : {PHASES}){
        write_phase(phase);
        assert(pins[12] && bits==0);
    }
    std::vector<int> expected={0,271,0x50,503,0x10};
    for(int i=0;i<15000;++i) expected.push_back(256+frame[i]);
    expected.push_back(0x13);
    for(int i=15000;i<30000;++i) expected.push_back(511-frame[i]);
    expected.push_back(0x12);
    assert(wire==expected);
}
""".replace("PHASES", ",".join(map(str, phases)))
)
with tempfile.TemporaryDirectory() as folder:
    exe = Path(folder) / "panel"
    subprocess.run(
        ["c++", "-std=c++17", "-x", "c++", "-", "-o", exe], input=capture.encode(), check=True
    )
    subprocess.run([exe], check=True)
print("Panel command stream and both 15000-byte planes OK")

# Exercise the firmware's power transitions, including partial driver failures.
power = scripts["wait_power"][0]["lambda"]
power_test = (
    """
#include <cassert>
#define id(x) x
#define ESP_LOGI(...)
#define ESP_LOGW(...)
struct esp_pm_config_t {int min_freq_mhz, max_freq_mhz;};
enum wifi_ps_type_t {WIFI_PS_NONE, WIFI_PS_MIN_MODEM, WIFI_PS_MAX_MODEM};
constexpr int ESP_OK=0;
bool allow_sleep=true, fail_cpu=false, fail_wifi=false;
struct {bool state;} force_awake{};
esp_pm_config_t cpu{240,240};
wifi_ps_type_t ps=WIFI_PS_MIN_MODEM;
int esp_pm_get_configuration(esp_pm_config_t *p){*p=cpu;return 0;}
int esp_pm_configure(esp_pm_config_t *p){if(fail_cpu)return -1;cpu=*p;return 0;}
int esp_wifi_get_ps(wifi_ps_type_t *p){*p=ps;return 0;}
int esp_wifi_set_ps(wifi_ps_type_t p){if(fail_wifi)return -1;ps=p;return 0;}
int esp_clk_cpu_freq(){return cpu.max_freq_mhz*1000000;}
void transition(bool enable){
"""
    + power
    + """
}
int main(){
    for(int i=0;i<4;++i){
        fail_cpu=i&1;fail_wifi=i&2;
        transition(true);transition(true);
        assert(cpu.max_freq_mhz==(fail_cpu?240:80));
        assert(ps==(fail_wifi?WIFI_PS_MIN_MODEM:WIFI_PS_MAX_MODEM));
        fail_cpu=fail_wifi=false;
        transition(false);transition(false);
        assert(cpu.max_freq_mhz==240 && ps==WIFI_PS_MIN_MODEM);
    }
    allow_sleep=false;transition(true);
    assert(cpu.max_freq_mhz==240 && ps==WIFI_PS_MIN_MODEM);
    allow_sleep=true;force_awake.state=true;transition(true);
    assert(cpu.max_freq_mhz==240 && ps==WIFI_PS_MIN_MODEM);
}
"""
)
with tempfile.TemporaryDirectory() as folder:
    exe = Path(folder) / "power"
    subprocess.run(
        ["c++", "-std=c++17", "-x", "c++", "-", "-o", exe],
        input=power_test.encode(),
        check=True,
    )
    subprocess.run([exe], check=True)
wait_index = next(i for i, step in enumerate(transfer) if "wait_until" in step)
busy_wait = transfer[wait_index]["wait_until"]
assert "gpio_get_level(GPIO_NUM_32)" in busy_wait["condition"]["lambda"]
timeout_test = (
    """
#include <cassert>
#include <cmath>
#include <algorithm>
#include <cstdint>
#define id(x) x
#define ESP_LOGI(...)
struct {float state;} room_t;
uint32_t limit(float t_in){
    room_t.state = t_in;
"""
    + busy_wait["timeout"]
    + """
}
int main(){
    assert(limit(40)==40000 && limit(20)==40000);
    assert(limit(16)==48000 && limit(13.6f)==52800);
    assert(limit(12)==56000 && limit(-10)==56000);
    assert(limit(NAN)==56000 && limit(INFINITY)==56000);
    for(int n=-400;n<=1250;++n){
        auto ms=limit(n/10.0f);
        assert(ms>=40000 && ms<=56000 && ms>=limit((n+1)/10.0f));
    }
}
"""
)
with tempfile.TemporaryDirectory() as folder:
    exe = Path(folder) / "timeout"
    subprocess.run(
        ["c++", "-std=c++17", "-x", "c++", "-", "-o", exe],
        input=timeout_test.encode(),
        check=True,
    )
    subprocess.run([exe], check=True)
print("Temperature-dependent BUSY timeout OK")
restore = {"script.execute": {"id": "wait_power", "enable": False}}
assert transfer[wait_index + 1] == restore
assert config["ota"][0]["on_begin"]["then"][0] == restore
sht = next(sensor for sensor in config["sensor"] if sensor["id"] == "sht_board")
assert sht["update_interval"] == "never"
for channel in ("temperature", "humidity"):
    assert sht[channel]["filters"][-1]["median"] == {
        "window_size": 3,
        "send_every": 3,
        "send_first_at": 3,
    }
print("Power transitions, OTA restore and sampling configuration OK")
