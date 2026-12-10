<p align="center"><img src="docs/logo.png" width="160" alt="CCV Calculator logo"></p>

<h1 align="center">OH CCV Calculator</h1>

<p align="center">
โปรแกรมสำหรับครีเอเตอร์ Once Human ช่วยเลือกว่าควรส่งไลฟ์ไหนบ้างในงานรายเดือน<br>
อ่านค่า Concurrent viewers จากภาพแคป YouTube Studio ให้อัตโนมัติ แล้วลองทุกชุดเพื่อหาชุดที่ได้มากที่สุด
</p>

<p align="center"><a href="../../releases/latest"><b>⬇ ดาวน์โหลดเวอร์ชันล่าสุด (Windows)</b></a></p>

![screenshot](docs/screenshot.png)

## ทำอะไรได้บ้าง

- **แคปภาพในตัว**: กดปุ่มลัด (เริ่มต้น `Ctrl+Alt+C` เปลี่ยนได้) แล้วลากเลือกพื้นที่แบบ Snipping Tool ภาพจะถูกบันทึกลงโฟลเดอร์ของรอบและอ่านค่าให้ทันที
- **โฟลเดอร์รอบ**: กด **รอบใหม่…** เลือกวันเริ่ม/วันจบจากปฏิทิน ระบบตั้งชื่อให้ เช่น `11 Dec 2026 - 10 Jan 2027` (แก้ชื่อเองได้)
- **Google Drive**: อัปโฟลเดอร์ของรอบขึ้น Drive และแชร์แบบ "ทุกคนที่มีลิงก์ดูได้" แล้วก๊อปลิงก์ให้ทันที (ตั้งให้อัปอัตโนมัติหลังแคปภาพก็ได้)
- **กรอก Google Form ให้**: ใส่ลิงก์ฟอร์มส่งงานรายเดือน โปรแกรมกรอก Discord, Region, ลิงก์ภาพ (Drive), Average CCV, ลิงก์ไลฟ์, ชั่วโมง (สูงสุด 20:00:00) และ Perm Items ให้ครบ คุณแค่ตรวจแล้วกด Submit
- **อัปเดตอัตโนมัติ**: เปิดโปรแกรมแล้วจะเช็คเวอร์ชันใหม่ เลือกได้ว่าจะ อัปเดตเลย / ไว้ทีหลัง / ข้ามเวอร์ชันนี้ (ปิดการเช็คได้ในหน้าตั้งค่า)
- อ่านภาพแคปหน้า **Video insights** ของไลฟ์แต่ละอัน (ความยาวไลฟ์, Peak, Average) ด้วย OCR ในเครื่อง ไม่ส่งภาพออกไปไหน
- รวมภาพของไลฟ์เดียวกันให้อัตโนมัติ (ดูจาก Video ID)
- ลองทุกชุดที่เป็นไปได้ตามเงื่อนไข เช่นจำนวนไลฟ์ขั้นต่ำ และชั่วโมงขั้นต่ำ/สูงสุด แล้วจัดอันดับตามรายได้
- คิด ACV ได้ทั้งแบบ **ถ่วงตามชั่วโมง** และแบบ **เฉลี่ยรายไลฟ์** และแสดงอีกแบบไว้เทียบเสมอ
- ถ้าไม่มีชุดไหนผ่านเงื่อนไข จะแนะนำว่าควรไลฟ์เพิ่มอีกกี่ชั่วโมง
- เลือก Rank และ Region ได้ ส่วนเรทค่าไลฟ์โหลดจากไฟล์ตั้งค่า

## วิธีใช้ (ไฟล์ .exe)

1. ดาวน์โหลด `OH-CCV-Calculator-Windows.zip` จากหน้า [Releases](../../releases/latest) แล้วแตกไฟล์
2. เปิด `OH-CCV-Calculator.exe`
3. **ใส่เรทค่าไลฟ์ (ครั้งแรกครั้งเดียว)**: ใน repo นี้ไม่มีเรทจริง ให้ก๊อป `ccv_rules.example.json` เป็น `ccv_rules.json` แล้วกรอกตัวเลขจากเอกสาร Creator Program ของคุณเอง จากนั้นกดปุ่ม **ไฟล์เรท…** ในโปรแกรมแล้วเลือกไฟล์นั้น
4. กด **รอบใหม่…** เพื่อสร้างโฟลเดอร์ของรอบ (หรือกด **เลือก…** ถ้ามีโฟลเดอร์อยู่แล้ว)
5. เปิด YouTube Studio → ไลฟ์ → **Insights** แล้วกด `Ctrl+Alt+C` ลากให้ครอบ**แถบ URL** (เพื่อให้ได้ Video ID), **รูปปกไลฟ์ (มุมซ้ายบน)** และกล่อง **Concurrent viewers** ทำซ้ำทุกไลฟ์ (ถ้ามีภาพแคปไว้แล้ว ใส่ไว้ในโฟลเดอร์แล้วกด **สแกนภาพ** ก็ได้)
6. เช็กตาราง แถวสีแดงคือแถวที่อ่านค่าไม่ได้ ให้ดับเบิลคลิกเพื่อกรอกเอง ถ้าจะตัดไลฟ์ไหนออก คลิกช่อง **ใช้**
7. กด **คำนวณ**

> ค่าที่สแกนหรือแก้เองจะเก็บไว้ในไฟล์ `ccv_data.json` ในโฟลเดอร์ภาพ เปิดโปรแกรมครั้งต่อไปไม่ต้องสแกนใหม่

## กรอก Google Form

1. กด **คำนวณ** แล้วกด **กรอกฟอร์ม**
2. ใส่ลิงก์ฟอร์มของรอบนั้น และ Discord username (ใส่ครั้งเดียว โปรแกรมจำไว้)
3. โปรแกรมเลือกชุดไลฟ์ที่ค่าเฉลี่ยสูงสุดตามเงื่อนไข และเช็คลิงก์ YouTube ให้ ถ้า OCR อ่าน Video ID ผิด (เช่น `l` กับ `I`) จะแก้ให้เอง
4. กด **เปิดฟอร์มและกรอกให้**

ฟอร์มที่ต้องล็อกอิน Google (เช่นฟอร์มที่ตอบได้ครั้งเดียว) โปรแกรมอ่านคำถามเองไม่ได้ ให้ตั้ง bookmark **CCV กรอกฟอร์ม** ไว้ครั้งเดียว (ปุ่ม **ตั้ง Bookmark** ในหน้ากรอกฟอร์ม) จากนั้นเปิดฟอร์มแล้วกด bookmark นี้ ฟอร์มจะโหลดใหม่พร้อมคำตอบครบ โปรแกรมต้องเปิดอยู่ตอนกด

> ค่า Average CCV ที่กรอกให้คือค่าเฉลี่ยของ Average แต่ละไลฟ์ ตามที่ฟอร์มเขียนไว้ว่า "calculate the avg of your ACVs"

## Google Drive

ต้องตั้งค่าครั้งเดียว ใช้บัญชี Google ของคุณเอง และโปรแกรมขอสิทธิ์แค่ `drive.file` คือเห็นและแก้ได้เฉพาะไฟล์ที่โปรแกรมนี้สร้าง ไฟล์อื่นใน Drive โปรแกรมมองไม่เห็น

1. เข้า [Google Cloud Console](https://console.cloud.google.com/) แล้วสร้างโปรเจกต์ใหม่ (ตั้งชื่ออะไรก็ได้ เช่น `OH CCV`)
2. เมนู **APIs & Services → Library** ค้นหา **Google Drive API** แล้วกด **Enable**
3. เมนู **Google Auth Platform** (หรือ **OAuth consent screen**) กด Get started ใส่ชื่อแอปกับอีเมล เลือก **External** แล้วในหน้า **Audience** เพิ่มอีเมลของตัวเองเป็น Test user
4. เมนู **Clients → Create client** เลือก Application type เป็น **Desktop app** แล้วกด **Download JSON**
5. ในโปรแกรม กด **ตั้งค่า → เลือกไฟล์ client_secret…** เลือกไฟล์ที่โหลดมา แล้วกด **ล็อกอิน Google**
6. ถ้าเบราว์เซอร์ขึ้นว่า *Google hasn't verified this app* ให้กด **Continue** (เป็นแอปของคุณเอง)

> ถ้าแอปอยู่ในสถานะ Testing ระบบ Google จะให้ล็อกอินใหม่ประมาณทุก 7 วัน ถ้าไม่อยากล็อกอินบ่อย ไปที่หน้า Audience แล้วกด **Publish app**

จากนั้นกด **อัปขึ้น Drive** ได้เลย อัปครั้งต่อไปจะใช้โฟลเดอร์เดิม และอัปเฉพาะภาพใหม่หรือภาพที่เปลี่ยน

## รูปแบบไฟล์เรท `ccv_rules.json`

```json
{
  "ranks": ["Bronze", "Silver", "Gold"],
  "live_reward_ranks": ["Gold"],
  "defaults": { "min_lives": 5, "min_hours": 10, "max_hours": 20 },
  "regions": {
    "SEA": { "live_tiers": [[0, 0, 0], [20, 0, 0], [50, 0, 0]] }
  },
  "rank_tasks": { "Gold": ["..."] },
  "rank_standards": { "Gold": { "all": ["..."], "SEA": ["..."] } }
}
```

- `live_tiers`: แต่ละแถวคือ `[ACV ขั้นต่ำ, เงินต่อชั่วโมง, Crystgin]` เรียงจากน้อยไปมาก
- `defaults`: เงื่อนไขเริ่มต้นที่โปรแกรมกรอกให้ (แก้ในโปรแกรมได้)
- `live_reward_ranks`: แรงค์ที่มีค่าไลฟ์รายเดือน แรงค์อื่นจะแสดงแค่ข้อมูลและเกณฑ์ขึ้นแรงค์

## รันจากโค้ด

ต้องมี Python 3.10 ขึ้นไป (รองรับถึง 3.14)

```bash
pip install -r requirements.txt
python ccv_app.pyw
```

บน Windows ดับเบิลคลิก `Run CCV Calculator.bat` ได้เลย ครั้งแรกจะติดตั้งแพ็กเกจที่ต้องใช้ให้เอง

## หมายเหตุ

- โปรแกรมนี้ทำขึ้นเองโดยครีเอเตอร์ ไม่ใช่เครื่องมือทางการของ Once Human / NetEase ตัวเลขเป็นค่าประมาณ ยอดที่ได้จริงให้ยึดตามที่ทีมงานแจ้ง
- OCR ใช้ [RapidOCR](https://github.com/RapidAI/RapidOCR) (ONNX Runtime) ทำงานในเครื่องทั้งหมด

---

English: a small Windows tool for Once Human creators. It OCRs YouTube Studio live-stream insight screenshots (duration, peak and average concurrent viewers) and finds the combination of streams that earns the most under your program's rules. Payout rates are not included; copy `ccv_rules.example.json` to `ccv_rules.json` and fill in the rates from your own creator program document.

Made by MrSmitety · MIT License
