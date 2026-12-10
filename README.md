<p align="center"><img src="docs/logo.png" width="160" alt="CCV Calculator logo"></p>

<h1 align="center">OH CCV Calculator</h1>

<p align="center">
โปรแกรมสำหรับครีเอเตอร์ Once Human ช่วยเลือกว่าควรส่งไลฟ์ไหนบ้างในงานรายเดือน<br>
อ่านค่า Concurrent viewers จากภาพแคป YouTube Studio ให้อัตโนมัติ แล้วลองทุกชุดเพื่อหาชุดที่ได้มากที่สุด
</p>

<p align="center"><a href="../../releases/latest"><b>⬇ ดาวน์โหลดเวอร์ชันล่าสุด (Windows)</b></a></p>

![screenshot](docs/screenshot.png)

## ทำอะไรได้บ้าง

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
4. แคปหน้า YouTube Studio → ไลฟ์ → **Insights** ให้เห็นทั้งรูปปกไลฟ์ (มุมซ้ายบน) และกล่อง **Concurrent viewers** แล้วเก็บไว้ในโฟลเดอร์เดียวกัน 1 โฟลเดอร์ต่อ 1 รอบ
5. กด **เลือก…** เพื่อเลือกโฟลเดอร์ แล้วกด **สแกนภาพ**
6. เช็กตาราง แถวสีแดงคือแถวที่อ่านค่าไม่ได้ ให้ดับเบิลคลิกเพื่อกรอกเอง ถ้าจะตัดไลฟ์ไหนออก คลิกช่อง **ใช้**
7. กด **คำนวณ**

> ค่าที่สแกนหรือแก้เองจะเก็บไว้ในไฟล์ `ccv_data.json` ในโฟลเดอร์ภาพ เปิดโปรแกรมครั้งต่อไปไม่ต้องสแกนใหม่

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

ต้องมี Python 3.10 ขึ้นไป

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
