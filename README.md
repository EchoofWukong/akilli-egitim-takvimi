# 🎓 Akıllı Eğitim Takvimi ve Otomasyon Sistemi

**Kurum:** Yalova Üniversitesi, Çınarcık MYO
**Bölüm:** Kurumsal Bilişim Uzmanlığı
**Geliştirici:** Gökhan Onmaz

## 📌 Proje Hakkında
Bu proje, üniversitelerin standart ders ve sınav programı PDF'lerini (özellikle dikey/yatay birleştirilmiş hücrelere sahip karmaşık tabloları) analiz ederek öğretim görevlileri için akıllı bir otomasyon sistemine dönüştüren web tabanlı bir Python uygulamasıdır. 

Sistem; manuel veri girişini en aza indirir, hocaların programlarını otomatik ayıklar, derslik doluluklarını analiz eder ve olası program çakışmalarını önceden tespit ederek eğitim yönetimini dijitalleştirir.

## ✨ Öne Çıkan Özellikler (Nasıl Çalışır?)

* 🧠 **Akıllı Metin ve İsim Toleransı (Fuzzy Matching):** Sisteme giriş yaparken veya PDF okunurken harf hataları (örn: "halil arsan") veya Türkçe karakter eksiklikleri yapay zeka mantığıyla (`difflib`) tolere edilir ve doğru hocayla %100 eşleştirilir.
* 📄 **Gelişmiş PDF Çözümleyici (Parser):** PDF içindeki görünmez/beyaz yazıları, dikey birleştirilmiş uzun blok ders hücrelerini okuyabilir. Tablolardaki gün başlıklarını dinamik bularak sayfa yapısı değişse bile kusursuz veri çeker.
* 🚨 **Çakışma (Conflict) Algoritması:** Aynı hoca için aynı gün ve saatte birden fazla ders veya sınav girildiğinde sistem anında "⚠️ ÇAKIŞMA" uyarısı verir. Dersler ve sınavlar kendi içinde izole edilerek mantıksız uyarıların önüne geçilmiştir.
* 👑 **Yönetici (Admin) Dashboard'u:** Belirli hocalar (Örn: Halil ARSLAN) sisteme girdiğinde özel bir panel açılır. Bu panelden anlık olarak hangi dersliğin boş/dolu olduğu görülebilir ve tüm okulun programı yönetilebilir.
* ✏️ **Dinamik Kart İçi Düzenleme:** Takvimdeki herhangi bir dersin altındaki "Düzenle" butonuna basıldığında, yeni sayfa açmadan doğrudan kartın içinde saat, sınıf ve ders adı değiştirilebilir.

---

## 🚀 Kurulum Talimatları

Projeyi kendi bilgisayarınızda çalıştırmak için aşağıdaki adımları sırasıyla uygulayınız. Sisteminizde Python (3.7+) yüklü olmalıdır.

### 1. Gerekli Kütüphanelerin Yüklenmesi
Proje dizininde bir terminal (veya komut istemcisi/PowerShell) açın ve sistemin çalışması için gereken dış kütüphaneleri indirin:

```bash
pip install streamlit pdfplumber


### start 

streamlit run app.py