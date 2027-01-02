# ruff: noqa: E501
"""The instant parser: what a person says on the left, the commands it must give on the right."""

import random
import re
import time

import pytest

from localdive.agent.commands import ACTIONS, Command, _language, parse
from localdive.agent.phrases import LANGUAGES, LONG_KEYS

ENGLISH = """
open Settings                                        => open Settings
Open Settings.                                       => open Settings
please open the Settings                             => open Settings
Could you please open Settings for me?               => open Settings
Can you open the settings app, please?               => open settings app
Hey, open Firefox                                    => open Firefox
OK localdive, open Firefox                           => open Firefox
I want you to open Firefox                           => open Firefox
I'd like you to open the calculator                  => open calculator
Launch Firefox                                       => open Firefox
Start the calculator                                 => open calculator
Run Visual Studio Code                               => open Visual Studio Code
Open Files and go to Downloads                       => open Files | open Downloads
Open report.txt                                      => open report.txt
Open the report file                                 => open report file
Open the File menu                                   => open File menu
open the menu                                        => open menu
open Wi-Fi settings                                  => open Wi-Fi settings
open "My Notes"                                      => open My Notes
open “My Notes”                                      => open My Notes
Open example.com                                     => go to https://example.com
go to example.com                                    => go to https://example.com
Go to https://example.com/docs?a=1.                  => go to https://example.com/docs?a=1
open localhost:8000                                  => go to http://localhost:8000
open "localhost:3000/docs"                           => go to http://localhost:3000/docs
open "example.com"                                   => go to https://example.com
open "Firefox"                                       => open Firefox
open https://localhost:8443                          => go to https://localhost:8443
open https://127.0.0.1/docs                          => go to https://127.0.0.1/docs
open 127.0.0.1:8000                                  => go to http://127.0.0.1:8000
open localhost.example.com                           => go to https://localhost.example.com
open 123.example.com                                 => go to https://123.example.com
go to wikipedia.org and search for cats              => go to https://wikipedia.org | search for "cats"
Go to Privacy                                        => open Privacy
open Settings, then Appearance, and turn on dark mode => open Settings | click Appearance | turn on dark mode
Open Settings, go to Appearance and turn on Dark mode => open Settings | open Appearance | turn on Dark mode
Open Settings > Appearance > Dark mode               => open Settings | click Appearance | click Dark mode
open Settings; click Privacy; turn off Usage statistics => open Settings | click Privacy | turn off Usage statistics
Open Settings. Click Privacy. Go back.               => open Settings | click Privacy | go back
First open Settings, then click Privacy, and finally go back => open Settings | click Privacy | go back
Click OK                                             => click OK
click on OK                                          => click OK
Click the OK button                                  => click OK button
click the Back button                                => click Back button
Press the OK button                                  => click OK button
Hit Save                                             => click Save
tap Continue                                         => click Continue
Click "Save as..."                                   => click Save as...
Click the "Sign in" link                             => click Sign in link
click the 'OK' button                                => click OK button
click Sync now                                       => click Sync now
Click the Back button at (75, 137)                   => click Back button
Click Terms and Conditions                           => click Terms and Conditions
click the second Delete button                       => click second Delete button
Click the Save button in the toolbar                 => click Save button in the toolbar
Click on the number 7 button                         => click number 7 button
Click 7                                              => click 7
click the plus button                                => click plus button
click the Save button twice                          => double click Save button
Click Next three times                               => click Next | click Next | click Next
click Next 2 times                                   => click Next | click Next
click OK once                                        => click OK
double click report.txt                              => double click report.txt
double-click on the report icon                      => double click report icon
Right click the desktop                              => right click desktop
right-click Notes.md and choose Share                => right click Notes.md | select Share
Right click on report.txt and select Rename          => right click report.txt | select Rename
Click New note in the File menu                      => click File menu | click New note
choose Copy from the Edit menu                       => click Edit menu | click Copy
Choose Share from the context menu                   => click Share
select Large in the text size list                   => set text size list to "Large"
Choose Dark from the Theme dropdown                  => set Theme dropdown to "Dark"
select notes.txt in the list                         => select notes.txt
Select the Large option                              => select Large option
pick Blue                                            => select Blue
Press Enter                                          => press enter
press the enter key                                  => press enter
Enter                                                => press enter
Escape                                               => press esc
hit escape                                           => press esc
Press Ctrl+C                                         => press ctrl+c
ctrl+c                                               => press ctrl+c
press control and c                                  => press ctrl+c
press Ctrl + Shift + T                               => press ctrl+shift+t
press Cmd+,                                          => press cmd+,
Press Ctrl + ,                                       => press ctrl+,
press cmd-,                                          => press cmd+,
Ctrl+.                                               => press ctrl+.
press Ctrl++                                         => press ctrl++
press ctrl +, then press enter                       => press ctrl++ | press enter
open Notes, press Cmd+, and then press Escape        => open Notes | press cmd+, | press esc
type ctrl+, into the search box                      => type "ctrl+," into search box
press Ctrl+C.                                        => press ctrl+c
press cmd c                                          => press cmd+c
press command-shift-4                                => press cmd+shift+4
press alt-tab                                        => press alt+tab
Press F5                                             => press f5
press tab 3 times                                    => press tab 3 times
press the down arrow twice                           => press down 2 times
press page down                                      => press page_down
press 7                                              => press 7
press tab and enter                                  => press tab | press enter
Press Tab, then Enter                                => press tab | press enter
press the windows key                                => press win
press space                                          => press space
turn on dark mode                                    => turn on dark mode
Turn dark mode on                                    => turn on dark mode
switch on Bluetooth                                  => turn on Bluetooth
Enable Dark mode                                     => turn on Dark mode
turn off the Wi-Fi                                   => turn off Wi-Fi
disable Bluetooth                                    => turn off Bluetooth
toggle dark mode                                     => toggle dark mode
Switch to dark mode                                  => turn on dark mode
check the Buy milk checkbox                          => turn on Buy milk
tick Buy milk                                        => turn on Buy milk
check the box for Buy milk                           => turn on Buy milk
uncheck the Newsletter box                           => turn off Newsletter
Untick Newsletter                                    => turn off Newsletter
turn on dark mode and turn off Bluetooth             => turn on dark mode | turn off Bluetooth
type hello                                           => type "hello"
Type hello world                                     => type "hello world"
type "hello, world."                                 => type "hello, world."
type 'it is fine'                                    => type "it is fine"
Type Hello! How are you?                             => type "Hello! How are you?"
type it's fine                                       => type "it's fine"
Type hello world into the text editor                => type "hello world" into text editor
type "open Settings" into the search box             => type "open Settings" into search box
type "click OK and press enter" in the Message field => type "click OK and press enter" into Message field
Type buy milk in the New todo field                  => type "buy milk" into New todo field
write hello in the Message box                       => type "hello" into Message box
enter 42 in the Amount field                         => type "42" into Amount field
in the Name field type Ada Lovelace                  => type "Ada Lovelace" into Name field
Put "milk" into the New todo field                   => type "milk" into New todo field
type hello and press enter                           => type "hello" | press enter
Type "buy milk" and press Enter                      => type "buy milk" | press enter
type buy milk, then press enter                      => type "buy milk" | press enter
type buy milk into the New todo field and press enter => type "buy milk" into New todo field | press enter
type salt and pepper                                 => type "salt and pepper"
type bread, milk and eggs                            => type "bread, milk and eggs"
type 42                                              => type "42"
type the word enter                                  => type "enter"
Click the New todo field, type buy milk and press Enter => click New todo field | type "buy milk" | press enter
search for cats                                      => search for "cats"
Search for "cats and dogs"                           => search for "cats and dogs"
search cats on YouTube                               => go to https://www.youtube.com/results?search_query=cats
search YouTube for cats                              => go to https://www.youtube.com/results?search_query=cats
search for cat food on Amazon                        => go to https://www.amazon.com/s?k=cat+food
google the weather in Berlin                         => go to https://www.google.com/search?q=weather+in+Berlin
Look up Ada Lovelace on Wikipedia                    => go to https://www.wikipedia.org/search-redirect.php?search=Ada+Lovelace
search the web for local models                      => go to https://duckduckgo.com/?q=local+models
search for error on this page                        => search for "error" in page
find "total" on the page                             => search for "total" in page
scroll down                                          => scroll down 5
Scroll up a bit                                      => scroll up 3
scroll down a lot                                    => scroll down 15
scroll down 3 times                                  => scroll down 15
scroll down two pages                                => scroll down 20
scroll to the bottom                                 => scroll to the bottom
scroll all the way down                              => scroll to the bottom
Scroll to the top of the page                        => scroll to the top
scroll to the end of the page                        => scroll to the bottom
scroll to the Privacy section                        => scroll to Privacy section
scroll down in the list                              => scroll down 5
scroll down in the sidebar                           => scroll down 5 in sidebar
scroll right                                         => scroll right 5
set the volume to 50%                                => set volume to "50"
Set the Text size to Large                           => set Text size to "Large"
set volume to 30 percent                             => set volume to "30"
Change the language to German                        => set language to "German"
set Dark mode to on                                  => turn on Dark mode
clear the search field                               => clear search field
Drag the Volume slider to 80                         => set Volume slider to "80"
drag report.txt to the Archive folder                => drag report.txt to Archive folder
Drag report.txt onto the trash                       => drag report.txt to trash
move report.txt to the Archive folder                => drag report.txt to Archive folder
go back                                              => go back
Go back twice                                        => go back | go back
back                                                 => go back
go forward                                           => go forward
copy that                                            => press mod+c
copy                                                 => press mod+c
paste it                                             => press mod+v
undo                                                 => press mod+z
undo that                                            => press mod+z
select all                                           => press mod+a
select everything and copy it                        => press mod+a | press mod+c
save it                                              => press Save or mod+s
save the file                                        => press Save or mod+s
Open a new tab                                       => press mod+t
Next tab                                             => press ctrl+tab
Go to the next tab                                   => press ctrl+tab
Switch to the previous tab                           => press ctrl+shift+tab
Wechsle zum nächsten Tab                             => press ctrl+tab
Vorheriger Tab                                       => press ctrl+shift+tab
Ve a la siguiente pestaña                            => press ctrl+tab
Pestaña anterior                                     => press ctrl+shift+tab
Va à l'onglet suivant                                => press ctrl+tab
Onglet précédent                                     => press ctrl+shift+tab
Vai alla scheda successiva                           => press ctrl+tab
Scheda precedente                                    => press ctrl+shift+tab
Vá para a próxima aba                                => press ctrl+tab
Aba anterior                                         => press ctrl+shift+tab
次のタブに移動して                                            => press ctrl+tab
前のタブに切り替えて                                           => press ctrl+shift+tab
close this tab                                       => press mod+w
refresh the page                                     => press mod+r
close the window                                     => close the window
close this window                                    => close the window
Close Firefox                                        => close Firefox
quit the calculator                                  => close calculator
close the popup                                      => press esc
close the menu                                       => press esc
minimize the window                                  => minimize the window
Minimize Firefox                                     => minimize Firefox
switch to Firefox                                    => switch to Firefox
Switch to the Practice App window                    => switch to Practice App
Switch to Practice App                               => switch to Practice App
bring Firefox to the front                           => switch to Firefox
switch to the Privacy tab                            => click Privacy tab
wait 3 seconds                                       => wait 3 seconds
wait a moment                                        => wait
wait for 2 minutes                                   => wait 120 seconds
Wait two seconds and click OK                        => wait 2 seconds | click OK
point at the Save button                             => point at Save button
Where is the Save button?                            => point at Save button
Show me where the Save button is                     => point at Save button
show me the Save button                              => point at Save button
where do I change the language                       => point at language
highlight the Search field                           => point at Search field
click save and close the window                      => click save | close the window
open Firefox and go to example.com                   => open Firefox | go to https://example.com
open the calculator and press 7                      => open calculator | press 7
click File, then click Save                          => click File | click Save
click File then Save                                 => click File | press Save or mod+s
click Edit -> Copy                                   => click Edit | press Copy or mod+c
Click Settings, then Dark mode                       => click Settings | click Dark mode
click Delete next to report.txt                      => click Delete next to report.txt
click the Delete button next to report.txt           => click Delete button next to report.txt
turn on wifi and bluetooth                           => turn on wifi | turn on bluetooth
turn off the wifi and the bluetooth                  => turn off wifi | turn off bluetooth
click the search bar, type pizza and hit enter       => click search bar | type "pizza" | press enter
type hello world, then press enter twice             => type "hello world" | press enter 2 times
open chrome, go to youtube.com, search for lofi music => open chrome | go to https://youtube.com | search for "lofi music"
navigate to Settings, Privacy and security           => open Settings | click Privacy and security
page down                                            => press page_down
wait 2s                                              => wait 2 seconds
click accept all                                     => click accept all
scroll down until you see Reviews                    => scroll to Reviews
open settings, then privacy                          => open settings | click privacy
open settings, dark mode                             => open settings | click dark mode
click About                                          => click About
click the Name field and type Ada into it            => click Name field | type "Ada"
click the Name field and type "Ada" into it          => click Name field | type "Ada"
open the editor and write hello in it                => open editor | type "hello"
Open the calculator and press 7 on it                => open calculator | press 7
open the File menu and click Save in it              => open File menu | click Save
click What's new                                     => click What's new
click What is Python                                 => click What is Python
"""

ENGLISH_NONE = """
Make it a bit nicer
What is open?
What is the weather today?
How do I change the language?
write a poem about the sea
Write an email to Anna
type my name
type your answer
Type the code from the email
type hello please
type hello in Word
click it
click that
click it again
Click the button
click the blue one
click every checkbox
click all of them
If the box is checked, uncheck it
click OK unless it is disabled
click OK when the page has loaded
do not click OK
don't open Settings
Never click Delete
open Settings but do not change anything
open the document I worked on yesterday
open the most recent file
set a reminder to buy milk
set a timer for 5 minutes
set it to 50
book a table for two
send the report to Anna
Add buy milk to the todo list
add 5 and 7
Calculate 12 plus 30 on the calculator
close everything except Firefox
delete the last message
show me the news
tell me a joke
find the cheapest flight to Berlin and book it
click OK and tell me what happens
Dark mode checkbox
Settings
hello
thanks
where am I
where is my order
help
turn it on
open it
press any key
press and hold shift
Which apps are open
go to the next page and find the price
fill in the form
sort the list by name
rename report.txt to final.txt
replace the title with Summer
replace apples with oranges
move the meeting to Friday
move the mouse
type "hello
open spotify and play my playlist
minimize everything
uncheck all
check all boxes
check my email
fill Name with Ada and Email with ada@example.com
turn off the computer
save as report.txt
open my downloads folder
hold shift and press tab
turn up the volume
choose the second one
open spotify, play some music
open the calculator, add 5 and 7
type hello into it
type "hello" into it
type hello there
click the button in it
now press the button in it
click the icon next to it
click Save in it
click what is marked
"""

TURKISH = """
Ayarlar'ı aç                                         => open Ayarlar
ayarları aç                                          => open ayarlar
Ayarları açar mısın?                                 => open Ayarlar
Lütfen Ayarlar'ı aç                                  => open Ayarlar
Ayarlar uygulamasını aç                              => open Ayarlar uygulaması
Firefox'u aç                                         => open Firefox
Firefoxu başlat                                      => open Firefox
hesap makinesini aç                                  => open hesap makinesi
Hesap makinesini açabilir misin                      => open Hesap makinesi
example.com'a git                                    => go to https://example.com
example.com'u aç                                     => go to https://example.com
Ayarlar’ı aç                                         => open Ayarlar
chrome’u aç youtube.com’a git                        => open chrome | go to https://youtube.com
YouTube’da kedi ara                                  => go to https://www.youtube.com/results?search_query=kedi
Ctrl+S’ye bas                                        => press ctrl+s
Spotify’dan çık                                      => close Spotify
Open McDonald’s                                      => open McDonald’s
Type don’t panic                                     => type "don’t panic"
ouvre l’application Notes                            => open application Notes
İndirilenler'e git                                   => open İndirilenler
Ayarlar'ı aç, sonra Görünüm'e tıkla ve karanlık modu aç => open Ayarlar | click Görünüm | turn on karanlık mod
Ayarları açıp Görünüm'e tıkla                        => open Ayarlar | click Görünüm
Tamam'a tıkla                                        => click Tamam
Tamam düğmesine tıkla                                => click Tamam düğmesi
Kaydet butonuna bas                                  => click Kaydet butonu
Geri düğmesine bas                                   => click Geri düğmesi
"Farklı kaydet" düğmesine tıkla                      => click Farklı kaydet düğmesi
7'ye bas                                             => press 7
7 tuşuna bas                                         => press 7
Enter'a bas                                          => press enter
enter tuşuna bas                                     => press enter
Ctrl+C'ye bas                                        => press ctrl+c
Ctrl+,'e bas                                         => press ctrl+,
Ctrl++ tuşuna bas                                    => press ctrl++
ctrl c'ye bas                                        => press ctrl+c
Tab tuşuna 3 kez bas                                 => press tab 3 times
rapor.txt dosyasına çift tıkla                       => double click rapor.txt dosyası
Masaüstüne sağ tıkla                                 => right click Masaüstü
rapor.txt'ye sağ tıkla ve Yeniden adlandır'ı seç     => right click rapor.txt | select Yeniden adlandır
Sonraki'ne 2 kez tıkla                               => click Sonraki | click Sonraki
karanlık modu aç                                     => turn on karanlık mod
Karanlık modu etkinleştir                            => turn on Karanlık mod
Bluetooth'u kapat                                    => turn off Bluetooth
wifi'yi aç                                           => turn on wifi
Wi-Fi'yi kapat                                       => turn off Wi-Fi
karanlık moda geç                                    => turn on karanlık mod
Süt al kutusunu işaretle                             => turn on Süt al kutusu
merhaba yaz                                          => type "merhaba"
"merhaba dünya" yaz                                  => type "merhaba dünya"
Merhaba dünya yaz ve enter'a bas                     => type "Merhaba dünya" | press enter
merhaba yazıp enter'a bas                            => type "merhaba" | press enter
Mesaj alanına merhaba yaz                            => type "merhaba" into Mesaj alanı
Arama kutusuna kedi yaz                              => type "kedi" into Arama kutusu
Arama kutusuna "süt ve ekmek" yaz                    => type "süt ve ekmek" into Arama kutusu
kedi ara                                             => search for "kedi"
YouTube'da kedi ara                                  => go to https://www.youtube.com/results?search_query=kedi
internette yerel modeller ara                        => go to https://duckduckgo.com/?q=yerel+modeller
google'da hava durumu ara                            => go to https://www.google.com/search?q=hava+durumu
bu sayfada hata ara                                  => search for "hata" in page
aşağı kaydır                                         => scroll down 5
biraz aşağı kaydır                                   => scroll down 3
Yukarı kaydır                                        => scroll up 5
aşağı in                                             => scroll down 5
en alta in                                           => scroll to the bottom
Sayfanın sonuna git                                  => scroll to the bottom
en üste çık                                          => scroll to the top
sesi yüzde 50 yap                                    => set ses to "50"
Yazı boyutunu Büyük yap                              => set Yazı boyutu to "Büyük"
arama kutusunu temizle                               => clear arama kutusu
rapor.txt'yi Arşiv klasörüne sürükle                 => drag rapor.txt to Arşiv klasörü
geri dön                                             => go back
geri git                                             => go back
ileri git                                            => go forward
kopyala                                              => press mod+c
bunu kopyala                                         => press mod+c
yapıştır                                             => press mod+v
geri al                                              => press mod+z
hepsini seç                                          => press mod+a
tümünü seç ve kopyala                                => press mod+a | press mod+c
kaydet                                               => press Save or mod+s
yeni sekme aç                                        => press mod+t
sonraki sekmeye geç                                  => press ctrl+tab
önceki sekmeye dön                                   => press ctrl+shift+tab
sekmeyi kapat                                        => press mod+w
sayfayı yenile                                       => press mod+r
pencereyi kapat                                      => close the window
bu pencereyi kapat                                   => close the window
Firefox'u kapat                                      => close Firefox
pencereyi küçült                                     => minimize the window
Firefox'a geç                                        => switch to Firefox
Firefox penceresine geç                              => switch to Firefox
Gizlilik sekmesine geç                               => click Gizlilik sekmesi
3 saniye bekle                                       => wait 3 seconds
biraz bekle                                          => wait
Kaydet düğmesi nerede?                               => point at Kaydet düğmesi
Kaydet düğmesini göster                              => point at Kaydet düğmesi
Kaydet düğmesinin yerini göster                      => point at Kaydet düğmesi
Ayarlar'ı aç ve Gizlilik'e tıkla                     => open Ayarlar | click Gizlilik
hesap makinesini aç sonra 7'ye bas                   => open hesap makinesi | press 7
chrome'u aç youtube.com'a git                        => open chrome | go to https://youtube.com
wifi'yi kapat bluetooth'u aç                         => turn off wifi | turn on bluetooth
wifi ve bluetooth'u kapat                            => turn off wifi | turn off bluetooth
sesi kapat                                           => turn off ses
Mikrofonu aç                                         => turn on Mikrofon
İnterneti kapat                                      => turn off İnternet
Ses'i aç                                             => open Ses
Ses Kaydedici'yi aç                                  => open Ses Kaydedici
oturum aç düğmesine tıkla                            => click oturum aç düğmesi
youtube aç                                           => open youtube
google aç                                            => open google
Google Chrome'u aç                                   => open Google Chrome
Google Drive'ı aç                                    => open Google Drive
Google Chrome'a geç                                  => switch to Google Chrome
google git                                           => go to https://www.google.com/search?q=git
google hava durumu                                   => go to https://www.google.com/search?q=hava+durumu
google chrome nasıl açılır                           => go to https://www.google.com/search?q=chrome+nas%C4%B1l+a%C3%A7%C4%B1l%C4%B1r
Dosya menüsünden Kaydet'i seç                        => click Dosya menüsü | click Kaydet
dili İngilizce olarak ayarla                         => set dil to "İngilizce"
Süt al'ın işaretini kaldır                           => turn off Süt al
sayfanın başına dön                                  => scroll to the top
yorumlara kadar kaydır                               => scroll to yorumlar
5 saniye bekleyip Devam'a tıkla                      => wait 5 seconds | click Devam
yazı boyutunu nereden değiştiririm                   => point at yazı boyutu
bana kaydet düğmesini göster                         => point at kaydet düğmesi
rapor.txt'yi Arşiv'e taşı                            => drag rapor.txt to Arşiv
Ctrl ve S'ye bas                                     => press ctrl+s
Arama kutusuna tıkla ve içine kedi yaz               => click Arama kutusu | type "kedi"
Photo.png'nin yanındaki Aç düğmesine tıkla           => click Photo.png'nin yanındaki Aç düğmesi
"""

TURKISH_NONE = """
hava nasıl
bana bir şiir yaz
Anna'ya bir e-posta yaz
bunu yap
ona tıkla
her şeyi sil
Tamam'a tıklama
Ayarlar'ı açma
Spotify'da sonraki şarkıya geç
youtube'da lofi aç
Chrome'da Ayarlar'ı aç
Ayarlar'da wifi'yi kapat
Word'de Kaydet'e tıkla
Chrome'daki Geri'ye tıkla
WhatsApp'ta Ahmet'e merhaba yaz
düğmeye tıkla
5 dakikaya alarm kur
yapılacaklara süt al ekle
açık olan uygulamalar neler
dün çalıştığım belgeyi aç
merhaba
teşekkürler
Drücke nicht Enter
Drücke nicht Löschen
Klicke nicht Löschen
Scrolle nicht nach unten
Drücke auf keinen Fall Enter
hesap makinesini aç, 7 artı 5 yap
hepsini işaretle
diğer sekmeye geç
bilgisayarı kapat
Kaydet ve kapat düğmesine tıkla
mesajı gönder
silme
oraya merhaba yaz
içindeki düğmeye tıkla
yanındaki düğmeye tıkla
"""

GERMAN = """
Öffne die Einstellungen                              => open Einstellungen
Öffne bitte die Einstellungen                        => open Einstellungen
Bitte öffnen Sie Firefox                             => open Firefox
Google Chrome öffnen                                 => open Google Chrome
Google Kalender öffnen                               => open Google Kalender
Kannst du Firefox öffnen?                            => open Firefox
Starte den Taschenrechner                            => open Taschenrechner
Firefox starten                                      => open Firefox
Mach die Einstellungen auf                           => open Einstellungen
Gehe zu example.com                                  => go to https://example.com
Öffne die Einstellungen, dann Darstellung, und schalte den Dunkelmodus ein => open Einstellungen | click Darstellung | turn on Dunkelmodus
Klicke auf OK                                        => click OK
Klick auf die Schaltfläche Speichern                 => click Schaltfläche Speichern
Klicken Sie auf Weiter                               => click Weiter
Auf Speichern klicken                                => click Speichern
Drücke die Eingabetaste                              => press enter
Drücke Enter                                         => press enter
Drücke Strg+C                                        => press ctrl+c
Drücke Strg+,                                        => press ctrl+,
Drücke die Taste 7                                   => press 7
Doppelklicke auf bericht.txt                         => double click bericht.txt
Rechtsklick auf bericht.txt                          => right click bericht.txt
Schalte den Dunkelmodus ein                          => turn on Dunkelmodus
Schalte Bluetooth aus                                => turn off Bluetooth
Dunkelmodus einschalten                              => turn on Dunkelmodus
Aktiviere den Dunkelmodus                            => turn on Dunkelmodus
WLAN ausschalten                                     => turn off WLAN
Wähle Groß in der Liste Textgröße                    => set Liste Textgröße to "Groß"
Gib "Hallo Welt" ein                                 => type "Hallo Welt"
Schreibe Hallo Welt                                  => type "Hallo Welt"
Gib Milch in das Feld Neue Aufgabe ein               => type "Milch" into Feld Neue Aufgabe
Schreibe "Milch" in das Suchfeld                     => type "Milch" into Suchfeld
Schreibe Hallo und drücke Enter                      => type "Hallo" | press enter
Suche nach Katzen                                    => search for "Katzen"
Suche auf YouTube nach Katzen                        => go to https://www.youtube.com/results?search_query=Katzen
Suche im Internet nach lokalen Modellen              => go to https://duckduckgo.com/?q=lokalen+Modellen
Scrolle nach unten                                   => scroll down 5
Scrolle ein bisschen nach oben                       => scroll up 3
Scrolle ganz nach unten                              => scroll to the bottom
Scrolle zum Anfang                                   => scroll to the top
Stelle die Lautstärke auf 50 Prozent                 => set Lautstärke to "50"
Setze die Textgröße auf Groß                         => set Textgröße to "Groß"
Leere das Suchfeld                                   => clear Suchfeld
Ziehe bericht.txt in den Ordner Archiv               => drag bericht.txt to Ordner Archiv
Geh zurück                                           => go back
Zurück                                               => go back
Kopiere das                                          => press mod+c
Kopieren                                             => press mod+c
Einfügen                                             => press mod+v
Rückgängig                                           => press mod+z
Alles auswählen                                      => press mod+a
Speichern                                            => press Save or mod+s
Schließe das Fenster                                 => close the window
Fenster schließen                                    => close the window
Schließe Firefox                                     => close Firefox
Beende Firefox                                       => close Firefox
Minimiere das Fenster                                => minimize the window
Wechsle zu Firefox                                   => switch to Firefox
Warte 3 Sekunden                                     => wait 3 seconds
Wo ist die Schaltfläche Speichern?                   => point at Schaltfläche Speichern
Zeig mir den Knopf Speichern                         => point at Knopf Speichern
Klick mal auf Weiter                                 => click Weiter
Klicken Sie bitte auf die Schaltfläche OK            => click Schaltfläche OK
Klicke auf Nicht speichern                           => click Nicht speichern
Klick OK an                                          => click OK
Drücke zweimal Enter                                 => press enter 2 times
Drücke dreimal Tab                                   => press tab 3 times
Gib Hallo ein                                        => type "Hallo"
Gib im Suchfeld Katzen ein                           => type "Katzen" into Suchfeld
Trage Ada in das Feld Name ein                       => type "Ada" into Feld Name
Öffne den Editor und schreibe Hallo Welt             => open Editor | type "Hallo Welt"
Wähle Speichern aus dem Menü Datei                   => click Menü Datei | click Speichern
Schalte WLAN und Bluetooth aus                       => turn off WLAN | turn off Bluetooth
Schalte den Dunkelmodus um                           => toggle Dunkelmodus
Schalte auf Dunkelmodus um                           => turn on Dunkelmodus
Scrolle drei Seiten nach unten                       => scroll down 30
Warte 5 Sekunden und klicke dann auf Weiter          => wait 5 seconds | click Weiter
Wo kann ich die Sprache ändern?                      => point at Sprache
Verschiebe bericht.txt in den Ordner Archiv          => drag bericht.txt to Ordner Archiv
Klicke auf das Namensfeld und tippe Ada hinein       => click Namensfeld | type "Ada"
"""

GERMAN_NONE = """
Wie wird das Wetter?
Schreibe ein Gedicht über das Meer
Schreibe eine E-Mail an Anna
Klicke nicht auf OK
Klicke darauf
Stelle einen Wecker
Was ist offen?
Öffne das Dokument von gestern
Drucke das Dokument
Hallo
Klicke neben report.txt auf Löschen
Schreibe Hallo an Anna
Wähle im Menü Datei Speichern
Schließe alle Fenster
Lösche die Datei
Tippe hallo hinein
Klicke auf den Knopf daneben
Klicke auf was markiert ist
"""

SPANISH = """
Abre Configuración                                   => open Configuración
Por favor, abre la configuración                     => open configuración
¿Puedes abrir Firefox?                               => open Firefox
Abre Configuración, luego Apariencia y activa el modo oscuro => open Configuración | click Apariencia | turn on modo oscuro
Ve a example.com                                     => go to https://example.com
Haz clic en Guardar                                  => click Guardar
Haz clic en el botón Guardar                         => click botón Guardar
Pulsa Intro                                          => press enter
Presiona Ctrl+C                                      => press ctrl+c
Haz doble clic en informe.txt                        => double click informe.txt
Haz clic derecho en informe.txt                      => right click informe.txt
Activa el modo oscuro                                => turn on modo oscuro
Desactiva el Bluetooth                               => turn off Bluetooth
Escribe hola mundo                                   => type "hola mundo"
Escribe "hola" en el campo Mensaje                   => type "hola" into campo Mensaje
Escribe hola y pulsa Intro                           => type "hola" | press enter
Busca gatos                                          => search for "gatos"
Busca gatos en YouTube                               => go to https://www.youtube.com/results?search_query=gatos
Desplázate hacia abajo                               => scroll down 5
Sube                                                 => scroll up 5
Baja hasta el final                                  => scroll to the bottom
Vuelve atrás                                         => go back
Copia eso                                            => press mod+c
Pega                                                 => press mod+v
Deshacer                                             => press mod+z
Cierra la ventana                                    => close the window
Cierra Firefox                                       => close Firefox
Minimiza la ventana                                  => minimize the window
Cambia a Firefox                                     => switch to Firefox
Espera 3 segundos                                    => wait 3 seconds
¿Dónde está el botón Guardar?                        => point at botón Guardar
Haz clic en Eliminar junto a informe.txt             => click Eliminar junto a informe.txt
Desplázate un poco hacia abajo                       => scroll down 3
Pulsa tres veces Tab                                 => press tab 3 times
Escribe pizza en la barra de búsqueda y pulsa Intro  => type "pizza" into barra de búsqueda | press enter
Selecciona Español en la lista Idioma                => set lista Idioma to "Español"
Pon el volumen al 50 por ciento                      => set volumen to "50"
¿Dónde puedo cambiar el idioma?                      => point at idioma
Mueve informe.txt a la carpeta Archivo               => drag informe.txt to carpeta Archivo
Haz clic en el campo Nombre y escribe Ada dentro     => click campo Nombre | type "Ada"
"""

SPANISH_NONE = """
¿Qué tiempo hace?
Escribe un poema sobre el mar
No hagas clic en Guardar
Haz clic en eso
Hola
Escribe un correo a Anna
Abre mi correo
Envía el mensaje
Apaga el ordenador
Escribe hola ahí
Haz clic en el botón de al lado
"""

FRENCH = """
Ouvre les paramètres                                 => open paramètres
Ouvre les Paramètres, puis Apparence, et active le mode sombre => open Paramètres | click Apparence | turn on mode sombre
Peux-tu ouvrir Firefox ?                             => open Firefox
Lance la calculatrice                                => open calculatrice
Va sur example.com                                   => go to https://example.com
Clique sur Enregistrer                               => click Enregistrer
Clique sur le bouton OK                              => click bouton OK
Appuie sur Entrée                                    => press enter
Appuie sur Ctrl+C                                    => press ctrl+c
Appuie sur Ctrl+,                                    => press ctrl+,
Double-clique sur rapport.txt                        => double click rapport.txt
Fais un clic droit sur rapport.txt                   => right click rapport.txt
Active le mode sombre                                => turn on mode sombre
Désactive le Bluetooth                               => turn off Bluetooth
Écris bonjour                                        => type "bonjour"
Écris "bonjour" dans le champ Message                => type "bonjour" into champ Message
Tape bonjour et appuie sur Entrée                    => type "bonjour" | press enter
Cherche des chats                                    => search for "chats"
Cherche des chats sur YouTube                        => go to https://www.youtube.com/results?search_query=chats
Fais défiler vers le bas                             => scroll down 5
Descends tout en bas                                 => scroll to the bottom
Remonte en haut de la page                           => scroll to the top
Retour                                               => go back
Copie ça                                             => press mod+c
Colle                                                => press mod+v
Annuler                                              => None
Ferme la fenêtre                                     => close the window
Ferme Firefox                                        => close Firefox
Réduis la fenêtre                                    => minimize the window
Passe à Firefox                                      => switch to Firefox
Attends 3 secondes                                   => wait 3 seconds
Où est le bouton Enregistrer ?                       => point at bouton Enregistrer
Ouvre Chrome, va sur youtube.com et cherche de la musique => open Chrome | go to https://youtube.com | search for "musique"
Clique sur Supprimer à côté de rapport.txt           => click Supprimer à côté de rapport.txt
Clique sur Ne pas enregistrer                        => click Ne pas enregistrer
Appuie deux fois sur Entrée                          => press enter 2 times
Active le Wi-Fi et le Bluetooth                      => turn on Wi-Fi | turn on Bluetooth
Mets le volume à 50 %                                => set volume to "50"
Va en bas de la page                                 => scroll to the bottom
Ouvre un nouvel onglet                               => press mod+t
Clique sur le champ Nom et écris Ada dedans          => click champ Nom | type "Ada"
"""

FRENCH_NONE = """
Quel temps fait-il ?
Écris un poème sur la mer
Ne clique pas sur OK
Clique dessus
Bonjour
Écris un e-mail à Anna
Ouvre mes téléchargements
Éteins l'ordinateur
Écris bonjour dedans
Clique sur le bouton à côté
"""

ITALIAN = """
Apri le impostazioni                                 => open impostazioni
Apri Impostazioni, poi Aspetto e attiva la modalità scura => open Impostazioni | click Aspetto | turn on modalità scura
Puoi aprire Firefox?                                 => open Firefox
Avvia la calcolatrice                                => open calcolatrice
Vai su example.com                                   => go to https://example.com
Clicca su Salva                                      => click Salva
Fai clic sul pulsante OK                             => click pulsante OK
Premi Invio                                          => press enter
Premi Ctrl+C                                         => press ctrl+c
Fai doppio clic su rapporto.txt                      => double click rapporto.txt
Attiva la modalità scura                             => turn on modalità scura
Disattiva il Bluetooth                               => turn off Bluetooth
Scrivi ciao mondo                                    => type "ciao mondo"
Scrivi "ciao" nel campo Messaggio                    => type "ciao" into campo Messaggio
Scrivi ciao e premi Invio                            => type "ciao" | press enter
Cerca gatti                                          => search for "gatti"
Cerca gatti su YouTube                               => go to https://www.youtube.com/results?search_query=gatti
Scorri verso il basso                                => scroll down 5
Scorri fino in fondo                                 => scroll to the bottom
Torna indietro                                       => go back
Copia                                                => press mod+c
Incolla                                              => press mod+v
Chiudi la finestra                                   => close the window
Chiudi Firefox                                       => close Firefox
Passa a Firefox                                      => switch to Firefox
Aspetta 3 secondi                                    => wait 3 seconds
Dov'è il pulsante Salva?                             => point at pulsante Salva
Clicca su Elimina accanto a rapporto.txt             => click Elimina accanto a rapporto.txt
Clicca su Non salvare                                => click Non salvare
Premi due volte Invio                                => press enter 2 times
Imposta il volume al 50%                             => set volume to "50"
Scorri un po' verso il basso                         => scroll down 3
Dove posso cambiare la lingua?                       => point at lingua
Sposta rapporto.txt nella cartella Archivio          => drag rapporto.txt to cartella Archivio
Fai clic sul campo Nome e scrivi Ada dentro          => click campo Nome | type "Ada"
"""

ITALIAN_NONE = """
Che tempo fa?
Scrivi una poesia sul mare
Non cliccare su OK
Cliccaci sopra
Ciao
Seleziona Italiano dall'elenco Lingua
Spegni il computer
Scrivi ciao dentro
Clicca sul pulsante accanto
"""

PORTUGUESE = """
Abra as configurações                                => open configurações
Abra Configurações, depois Aparência e ative o modo escuro => open Configurações | click Aparência | turn on modo escuro
Você pode abrir o Firefox?                           => open Firefox
Vá para example.com                                  => go to https://example.com
Clique em Salvar                                     => click Salvar
Clique no botão OK                                   => click botão OK
Pressione Enter                                      => press enter
Pressione Ctrl+C                                     => press ctrl+c
Clique duas vezes em relatorio.txt                   => double click relatorio.txt
Ative o modo escuro                                  => turn on modo escuro
Desative o Bluetooth                                 => turn off Bluetooth
Digite olá mundo                                     => type "olá mundo"
Digite "olá" no campo Mensagem                       => type "olá" into campo Mensagem
Digite olá e pressione Enter                         => type "olá" | press enter
Pesquise gatos                                       => search for "gatos"
Pesquise gatos no YouTube                            => go to https://www.youtube.com/results?search_query=gatos
Role para baixo                                      => scroll down 5
Role até o final                                     => scroll to the bottom
Volte                                                => go back
Copie                                                => press mod+c
Cole                                                 => press mod+v
Feche a janela                                       => close the window
Feche o Firefox                                      => close Firefox
Mude para o Firefox                                  => switch to Firefox
Espere 3 segundos                                    => wait 3 seconds
Onde está o botão Salvar?                            => point at botão Salvar
Clique em Excluir ao lado de relatorio.txt           => click Excluir ao lado de relatorio.txt
Clique em Não salvar                                 => click Não salvar
Selecione Português na lista Idioma                  => set lista Idioma to "Português"
Defina o volume para 50%                             => set volume to "50"
Role um pouco para baixo                             => scroll down 3
Onde posso mudar o idioma?                           => point at idioma
Clique no campo Nome e escreva Ada nele              => click campo Nome | type "Ada"
"""

PORTUGUESE_NONE = """
Como está o tempo?
Escreva um poema sobre o mar
Não clique em OK
Clique nisso
Olá
Escreva um e-mail para Anna
Desligue o computador
Escreva olá aqui
Clique no botão ao lado
"""

JAPANESE = """
設定を開いて                                         => open 設定
設定を開いてください。                               => open 設定
まず設定を開く                                       => open 設定
Firefoxを開いて                                      => open Firefox
Firefoxを起動して                                    => open Firefox
Visual Studio Codeを起動してください                 => open Visual Studio Code
GitHub Desktopを開いて                               => open GitHub Desktop
report.txtを開いて                                   => open report.txt
「My Notes」を開いて                                 => open My Notes
example.comを開いて                                  => go to https://example.com
「example.com」を開いて                              => go to https://example.com
example.comに移動して                                => go to https://example.com
https://example.com/docs?a=1を開いて                 => go to https://example.com/docs?a=1
localhost:8000を開いて                               => go to http://localhost:8000
ダウンロードへ移動                                   => open ダウンロード
Google を開いて                                      => open Google
OKをクリック                                         => click OK
OKボタンをクリックしてください                       => click OKボタン
保存ボタンをクリックして                             => click 保存ボタン
続行をタップして                                     => click 続行
「名前を付けて保存」をクリック                       => click 名前を付けて保存
「保存して閉じる」ボタンをクリック                   => click 保存して閉じるボタン
Search をクリック                                    => click Search
次を3回クリックして                                  => click 次 | click 次 | click 次
report.txtをダブルクリックして                       => double click report.txt
デスクトップを右クリック                             => right click デスクトップ
Notes.mdを右クリックして共有を選択                   => right click Notes.md | select 共有
ファイルメニューから新規作成をクリック               => click ファイルメニュー | click 新規作成
はいをクリック                                       => click はい
Enterを押して                                        => press enter
エンターキーを押してください                         => press enter
エスケープを押して                                   => press esc
Ctrl+Cを押して                                       => press ctrl+c
コマンド＋Cを押して                                  => press cmd+c
コントロールとCを押して                              => press ctrl+c
Ctrl+Shift+Tを押して                                 => press ctrl+shift+t
Ctrl+,を押して                                           => press ctrl+,
Tabを3回押して                                       => press tab 3 times
Tabを３回押して                                      => press tab 3 times
下矢印を2回押して                                    => press down 2 times
TabとEnterを押して                                   => press tab | press enter
F5を押して                                           => press f5
7を押して                                            => press 7
保存ボタンを押して                                   => click 保存ボタン
次を押して                                           => click 次
「  猫と犬  」と入力して、Enterを押して             => type "  猫と犬  " | press enter
こんにちはと入力して                                 => type "こんにちは"
Hello Worldと入力してください                        => type "Hello World"
「こんにちは、世界。」と入力して                     => type "こんにちは、世界。"
「設定を開いて、Enterを押す」と入力して              => type "設定を開いて、Enterを押す"
『まずOKをクリック、それから保存』と入力             => type "まずOKをクリック、それから保存"
検索欄に「猫と犬」と入力して                         => type "猫と犬" into 検索欄
検索ボックスに"OpenAI API"を入力して                 => type "OpenAI API" into 検索ボックス
メッセージ欄にこんにちはと入力                       => type "こんにちは" into メッセージ欄
名前フィールドにAda Lovelaceと入力して               => type "Ada Lovelace" into 名前フィールド
金額欄に42と入力                                     => type "42" into 金額欄
塩と胡椒と入力して                                   => type "塩と胡椒"
「Enter」と入力して                                  => type "Enter"
下にスクロール                                       => scroll down 5
下にスクロールして                                   => scroll down 5
少し下にスクロールして                               => scroll down 3
上に少しスクロールして                               => scroll up 3
下に大きくスクロール                                 => scroll down 15
下に3回スクロールして                                => scroll down 15
下に三回スクロールして                               => scroll down 15
下に2ページスクロール                                => scroll down 20
右にスクロールして                                   => scroll right 5
左にスクロール                                       => scroll left 5
一番下までスクロールして                             => scroll to the bottom
ページの一番上までスクロール                         => scroll to the top
サイドバーを下にスクロールして                       => scroll down 5 in サイドバー
リストを下にスクロールして                           => scroll down 5
レビューまでスクロールして                           => scroll to レビュー
保存ボタンはどこ？                                   => point at 保存ボタン
保存ボタンはどこですか？                             => point at 保存ボタン
保存ボタンはどこにありますか                         => point at 保存ボタン
保存ボタンの場所を教えて                             => point at 保存ボタン
保存ボタンを指して                                   => point at 保存ボタン
保存ボタンを見せて                                   => point at 保存ボタン
検索欄をハイライトして                               => point at 検索欄
言語はどこで変更できますか？                         => point at 言語
コピーして                                           => press mod+c
貼り付けて                                           => press mod+v
元に戻して                                           => press mod+z
全選択                                                  => press mod+a
改行                                                   => press enter
保存                                                   => press Save or mod+s
最小化                                                  => minimize the window
すべて選択してコピーして                             => press mod+a | press mod+c
保存して                                             => press Save or mod+s
新しいタブを開いて                                   => press mod+t
このタブを閉じて                                     => press mod+w
ページを再読み込みして                               => press mod+r
戻って                                               => go back
2回戻って                                            => go back | go back
進んで                                               => go forward
ダークモードをオンにして                             => turn on ダークモード
Bluetoothをオフにして                                => turn off Bluetooth
Firefoxに切り替えて                                  => switch to Firefox
プライバシータブに切り替えて                         => click プライバシータブ
ウィンドウを閉じて                                   => close the window
Firefoxを閉じて                                      => close Firefox
メニューを閉じて                                     => press esc
ウィンドウを最小化して                               => minimize the window
猫を検索して                                         => search for "猫"
YouTubeで猫を検索して                                => go to https://www.youtube.com/results?search_query=%E7%8C%AB
3秒待って                                            => wait 3 seconds
設定を開いて、外観をクリックして、ダークモードをオンにして => open 設定 | click 外観 | turn on ダークモード
設定を開いて、それからプライバシーをクリックしてください => open 設定 | click プライバシー
検索欄をクリックして「こんにちは、世界。」と入力してEnterを押して => click 検索欄 | type "こんにちは、世界。" | press enter
検索欄に「A、B。それからC→D」と入力してEnterを押して => type "A、B。それからC→D" into 検索欄 | press enter
メモ帳を開いてから「牛乳を買う、それから帰る」と入力して保存して => open メモ帳 | type "牛乳を買う、それから帰る" | press Save or mod+s
Firefoxを開いてexample.comに移動して                 => open Firefox | go to https://example.com
電卓を開いて7を押して                                => open 電卓 | press 7
検索欄をクリックして、そこにAdaと入力して            => click 検索欄 | type "Ada"
3秒待ってからOKをクリックして                        => wait 3 seconds | click OK
設定を開く。プライバシーをクリック。戻る。           => open 設定 | click プライバシー | go back
設定を開く → 外観 → ダークモード                    => open 設定 | click 外観 | click ダークモード
こんにちはと入力してEnterを押して                    => type "こんにちは" | press enter
保存して、閉じるボタンをクリック                     => press Save or mod+s | click 閉じるボタン
それからOKをクリックして                             => click OK
次に、保存をクリックして                             => click 保存
最後にEnterを押して                                  => press enter
設定を開いて。次に保存をクリックして                 => open 設定 | click 保存
その後で保存をクリックして                           => click 保存
そのあとで、Enterを押して                            => press enter
設定を開いて、その後で保存をクリックして             => open 設定 | click 保存
それから検索欄に猫と入力して                         => type "猫" into 検索欄
次に進むをクリックして                               => click 次に進む
次に再生をクリックして                               => click 次に再生
あとで読むをクリックして                             => click あとで読む
最後に使ったファイルを開いて                         => open 最後に使ったファイル
その後の予定を開いて                                 => open その後の予定
"""

JAPANESE_NONE = """
今日の天気は？
海についての詩を書いて
Annaにメールを書いて
自分の名前を入力して
パスワードを入力して
それを入力して
OKをクリックしないで
設定を開かないで
ボタンを押して
ボタンをクリックして
それをクリックして
すべてのチェックボックスをクリックして
昨日編集したファイルを開いて
最新のファイルを開いて
青いのをクリックして
Enterと入力して
検索欄に入力して
保存して閉じるボタンをクリック
ニュースを見せて
私はどこ？
私の注文はどこ？
何かキーを押して
Shiftを押し続けて
パソコンをオフにして
PCを閉じて
こんにちは
ありがとう
設定
「こんにちは
そこにこんにちはと入力して
隣のボタンをクリックして
Spotifyを開いて、音楽を再生して
設定を開いて、天気はどう？
もしチェックされていたらオフにして
OKをクリックしてどうなるか教えて
Wordにこんにちはと入力して
ボタンをクリックして、そこにAdaと入力して
プライバシーのタブを閉じて
上矢印
そして父になるを検索して
それから帰ると入力して
あとで、保存をクリックして
それから保存しないで
"""

CHINESE = """
打开设置                                                 => open 设置
请打开Firefox                                           => open Firefox
打开example.com                                        => go to https://example.com
点击确定                                                 => click 确定
点击 确定                                                => click 确定
点击下一步三次                                              => click 下一步 | click 下一步 | click 下一步
双击report.txt                                         => double click report.txt
右键点击桌面                                               => right click 桌面
输入你好                                                 => type "你好"
在搜索框中输入“猫和狗”                                         => type "猫和狗" into 搜索框
按回车                                                  => press enter
按回车键                                                 => press enter
按Ctrl+C                                              => press ctrl+c
按Tab3次                                               => press tab 3 times
按下箭头两次                                               => press down 2 times
复制                                                   => press mod+c
撤销                                                   => press mod+z
保存                                                   => press Save or mod+s
全选                                                   => press mod+a
刷新页面                                                 => press mod+r
返回                                                   => go back
向下滚动                                                 => scroll down 5
稍微向下滚动                                               => scroll down 3
向下滚动3次                                               => scroll down 15
向上滚动两页                                               => scroll up 20
滚动到底部                                                => scroll to the bottom
切换到Firefox                                           => switch to Firefox
关闭Firefox                                            => close Firefox
关闭窗口                                                 => close the window
等3秒                                                  => wait 3 seconds
打开设置然后点击隐私                                           => open 设置 | click 隐私
打开设置，然后点击隐私。                                         => open 设置 | click 隐私
先打开记事本，再输入你好                                         => open 记事本 | type "你好"
输入你好然后按回车                                            => type "你好" | press enter
点击搜索框，在那里输入Ada                                       => click 搜索框 | type "Ada"
点击允许一次                                               => click 允许一次
点击再试一次                                               => click 再试一次
点击不再提醒                                               => click 不再提醒
点击稍后再试                                               => click 稍后再试
点击最后一页                                               => click 最后一页
点击类别                                                 => click 类别
点击保存按钮                                               => click 保存按钮
点击确定按钮                                               => click 确定按钮
按下一步                                                 => click 下一步
按下箭头                                                 => press down
按删除                                                  => click 删除
按Enter                                               => press enter
按Ctrl加C                                              => press ctrl+c
按Tab３次                                               => press tab 3 times
开启深色模式                                               => turn on 深色模式
禁用蓝牙                                                 => turn off 蓝牙
选择隐私                                                 => select 隐私
访问example.com                                        => go to https://example.com
转到设置                                                 => open 设置
切换到隐私标签页                                             => click 隐私标签页
关闭菜单                                                 => press esc
后退                                                   => go back
前进                                                   => go forward
等３秒                                                  => wait 3 seconds
等2分钟                                                 => wait 120 seconds
在侧边栏里向下滚动                                            => scroll down 5 in 侧边栏
滚动到评论                                                => scroll to 评论
滚动到评论的底部                                             => scroll to the bottom of 评论
滚动到最底部                                               => scroll to the bottom
复制、粘贴                                                => press mod+c | press mod+v
打开设置再点击隐私                                            => open 设置 | click 隐私
打开设置，最后点击隐私                                          => open 设置 | click 隐私
点击保存                                                 => click 保存
点击复制链接                                               => click 复制链接
点击退出登录                                               => click 退出登录
点击等级                                                 => click 等级
首先，打开设置，然后点击隐私                                       => open 设置 | click 隐私
localdive，打开设置然后点击隐私                                 => open 设置 | click 隐私
下一个标签页                                               => press ctrl+tab
下一个选项卡                                               => press ctrl+tab
切换到上一个标签页                                            => press ctrl+shift+tab
在搜索框中输入你好，世界                                         => type "你好，世界" into 搜索框
打开设置。谢谢                                              => open 设置
在搜索框中输入你好，点击再来一局                                     => type "你好" into 搜索框 | click 再来一局
点击不再提醒，然后点击确定                                        => click 不再提醒 | click 确定
点击稍后再试，然后点击确定                                        => click 稍后再试 | click 确定
输入你好、世界，然后按回车                                        => type "你好、世界" | press enter
点击确定再来一局，然后点击X                                       => click 确定再来一局 | click X
在搜索框中输入你好，现在出发                                       => type "你好，现在出发" into 搜索框
"""

CHINESE_NONE = """
设置
今天天气怎么样？
打开设置吗
如果勾选了就关闭它
点击确定或者取消
点击哪个按钮
点击所有复选框
不要点击确定
别打开设置
按住Shift
点击按钮
点击它
输入密码
输入
写一首诗
关闭电脑
打开Spotify，播放音乐
点击旁边的按钮
在Word里输入你好
输入你好按回车
打开设置后点击隐私
打開設定
打开记事本输入你好
打开Chrome访问example.com
切换到Firefox按回车
点击确定关闭窗口
打开设置后选择隐私
点击确定或取消
写一段自我介绍
写一个函数
打开设置吧
关闭蓝牙
打开蓝牙
点击某个按钮
选择一个文件
打开设置等3秒
点击确定等一下
在搜索框中输入你好，世界，点击再来一局
在搜索框中输入你好，世界，点击不再提醒
打开设置然后
打开设置接着
关闭电脑然后重启
退出登录
退出全屏
"""

HINDI = """
सेटिंग खोलो                                           => open सेटिंग
सेटिंग खोलो।                                          => open सेटिंग
सेटिंग खोल दो                                         => open सेटिंग
सेटिंग्स खोल दीजिए                                    => open सेटिंग्स
सेटिंग खोलो धन्यवाद।                                  => open सेटिंग
कृपया सेटिंग्स खोलें                                   => open सेटिंग्स
प्लीज़ Firefox खोलिए                                   => open Firefox
कैलकुलेटर शुरू करो                                     => open कैलकुलेटर
example.com खोलो                                     => go to https://example.com
example.com पर जाओ                                   => go to https://example.com
https://example.com/docs?a=1 खोलो                    => go to https://example.com/docs?a=1
सेटिंग खोलो, फिर दिखावट पर क्लिक करो और डार्क मोड चालू करो => open सेटिंग | click दिखावट | turn on डार्क मोड
सेटिंग खोलो। गोपनीयता पर क्लिक करो। वापस जाओ।          => open सेटिंग | click गोपनीयता | go back
OK पर क्लिक करो                                       => click OK
सेव बटन पर क्लिक करें                                 => click सेव बटन
जारी रखें पर टैप करो                                  => click जारी रखें
अगला पर 3 बार क्लिक करो                               => click अगला | click अगला | click अगला
report.txt पर डबल क्लिक करो                           => double click report.txt
डेस्कटॉप पर राइट क्लिक करो                             => right click डेस्कटॉप
report.txt पर राइट क्लिक करो और नाम बदलें चुनो         => right click report.txt | select नाम बदलें
फ़ाइल मेनू से नया नोट क्लिक करो                         => click फ़ाइल मेनू | click नया नोट
एंटर दबाओ                                             => press enter
Enter दबाएँ                                           => press enter
Ctrl+C दबाओ                                           => press ctrl+c
कंट्रोल और C दबाओ                                     => press ctrl+c
कंट्रोल + शिफ्ट + T दबाओ                              => press ctrl+shift+t
Tab 3 बार दबाओ                                        => press tab 3 times
7 दबाओ                                                => press 7
सेव बटन दबाओ                                         => click सेव बटन
डार्क मोड चालू करो                                    => turn on डार्क मोड
डार्क मोड ऑन करें                                     => turn on डार्क मोड
ब्लूटूथ बंद करो                                       => turn off ब्लूटूथ
वाई-फ़ाई ऑफ करो                                       => turn off वाई-फ़ाई
ब्लूटूथ और वाई-फ़ाई बंद करो                           => turn off ब्लूटूथ | turn off वाई-फ़ाई
नमस्ते टाइप करो                                       => type "नमस्ते"
"नमस्ते दुनिया" टाइप करो                               => type "नमस्ते दुनिया"
सर्च बॉक्स में "बिल्ली और कुत्ता" टाइप करो             => type "बिल्ली और कुत्ता" into सर्च बॉक्स
मैसेज फ़ील्ड में नमस्ते लिखो                           => type "नमस्ते" into मैसेज फ़ील्ड
नमस्ते टाइप करो और Enter दबाओ                         => type "नमस्ते" | press enter
नाम फ़ील्ड पर क्लिक करो और उसमें Ada टाइप करो           => click नाम फ़ील्ड | type "Ada"
बिल्ली खोजो                                           => search for "बिल्ली"
YouTube पर बिल्ली सर्च करो                            => go to https://www.youtube.com/results?search_query=%E0%A4%AC%E0%A4%BF%E0%A4%B2%E0%A5%8D%E0%A4%B2%E0%A5%80
इंटरनेट पर स्थानीय मॉडल खोजो                           => go to https://duckduckgo.com/?q=%E0%A4%B8%E0%A5%8D%E0%A4%A5%E0%A4%BE%E0%A4%A8%E0%A5%80%E0%A4%AF+%E0%A4%AE%E0%A5%89%E0%A4%A1%E0%A4%B2
इस पेज पर त्रुटि खोजो                                 => search for "त्रुटि" in page
नीचे स्क्रॉल करो                                       => scroll down 5
थोड़ा नीचे स्क्रॉल करें                                => scroll down 3
ऊपर थोड़ा स्क्रॉल करो                                  => scroll up 3
बहुत नीचे स्क्रॉल करो                                  => scroll down 15
नीचे 3 बार स्क्रॉल करो                                 => scroll down 15
नीचे 2 पेज स्क्रॉल करो                                 => scroll down 20
बाएँ स्क्रॉल करो                                       => scroll left 5
दाएँ स्क्रॉल करो                                       => scroll right 5
सबसे नीचे स्क्रॉल करो                                  => scroll to the bottom
पेज के सबसे ऊपर जाओ                                   => scroll to the top
समीक्षा तक स्क्रॉल करो                                 => scroll to समीक्षा
साइडबार में नीचे स्क्रॉल करो                           => scroll down 5 in साइडबार
वॉल्यूम 50% पर सेट करो                                => set वॉल्यूम to "50"
सर्च बॉक्स साफ़ करो                                    => clear सर्च बॉक्स
वापस जाओ                                              => go back
आगे जाओ                                               => go forward
कॉपी करो                                              => press mod+c
पेस्ट करो                                             => press mod+v
कट करो                                                => press mod+x
अनडू करो                                              => press mod+z
सब कुछ सेलेक्ट करो                                    => press mod+a
सब कुछ सेलेक्ट करो और कॉपी करो                        => press mod+a | press mod+c
सेव करो                                               => press Save or mod+s
नया टैब खोलो                                          => press mod+t
यह टैब बंद करो                                        => press mod+w
अगले टैब पर जाओ                                       => press ctrl+tab
पिछले टैब पर जाओ                                      => press ctrl+shift+tab
पेज रिफ्रेश करो                                       => press mod+r
विंडो बंद करो                                         => close the window
Firefox बंद करो                                       => close Firefox
मेनू बंद करो                                          => press esc
विंडो मिनिमाइज़ करो                                   => minimize the window
Firefox पर स्विच करो                                  => switch to Firefox
गोपनीयता टैब पर स्विच करो                             => click गोपनीयता टैब
3 सेकंड रुको                                          => wait 3 seconds
३ सेकंड रुको                                          => wait 3 seconds
2 मिनट इंतज़ार करो                                    => wait 120 seconds
थोड़ा रुको                                            => wait
सेव बटन कहाँ है?                                      => point at सेव बटन
सेव बटन दिखाओ                                        => point at सेव बटन
सर्च बॉक्स हाइलाइट करो                                => point at सर्च बॉक्स
भाषा कहाँ से बदलें?                                   => point at भाषा
"""

HINDI_NONE = """
आज मौसम कैसा है?
समुद्र पर एक कविता लिखो
अन्ना को एक ईमेल लिखो
मेरा नाम टाइप करो
पासवर्ड टाइप करो
इसे टाइप करो
OK पर क्लिक मत करो
सेटिंग मत खोलो
सेटिंग्स नहीं खोलो
बटन पर क्लिक करो
इसे क्लिक करो
सभी चेकबॉक्स पर क्लिक करो
कल संपादित फ़ाइल खोलो
अगर बॉक्स चेक है तो अनचेक करो
कंप्यूटर बंद करो
समाचार दिखाओ
मैं कहाँ हूँ?
नमस्ते
धन्यवाद
सेटिंग
Word में नमस्ते लिखो
उसमें नमस्ते टाइप करो
इसके पास का बटन क्लिक करो
"""

BENGALI = """
সেটিংস খোলো                                           => open সেটিংস
সেটিংস খুলুন।                                         => open সেটিংস
সেটিংস খুলে দাও                                       => open সেটিংস
সেটিংস খোলো ধন্যবাদ।                                  => open সেটিংস
দয়া করে Firefox খুলুন                                 => open Firefox
ক্যালকুলেটর শুরু করো                                   => open ক্যালকুলেটর
example.com খোলো                                     => go to https://example.com
example.com-এ যাও                                    => go to https://example.com
https://example.com/docs?a=1 খোলো                    => go to https://example.com/docs?a=1
সেটিংস খোলো, তারপর চেহারা-তে ক্লিক করো এবং ডার্ক মোড চালু করো => open সেটিংস | click চেহারা | turn on ডার্ক মোড
সেটিংস খোলো। গোপনীয়তা-য় ক্লিক করো। পেছনে যাও।        => open সেটিংস | click গোপনীয়তা | go back
OK-এ ক্লিক করো                                        => click OK
সেভ বাটনে ক্লিক করুন                                  => click সেভ বাটনে
চালিয়ে যান-এ ট্যাপ করো                                => click চালিয়ে যান
পরবর্তী-তে 3 বার ক্লিক করো                             => click পরবর্তী | click পরবর্তী | click পরবর্তী
report.txt-এ ডাবল ক্লিক করো                           => double click report.txt
ডেস্কটপে রাইট ক্লিক করো                               => right click ডেস্কটপে
ফাইল মেনু থেকে নতুন নোট ক্লিক করো                      => click ফাইল মেনু | click নতুন নোট
এন্টার চাপো                                           => press enter
Enter চাপুন                                           => press enter
Ctrl+C চাপো                                           => press ctrl+c
কন্ট্রোল এবং C চাপো                                    => press ctrl+c
কন্ট্রোল + শিফট + T চাপো                              => press ctrl+shift+t
Tab 3 বার চাপো                                        => press tab 3 times
7 চাপো                                                => press 7
সেভ বাটন চাপো                                         => click সেভ বাটন
ডার্ক মোড চালু করো                                    => turn on ডার্ক মোড
ডার্ক মোড অন করুন                                     => turn on ডার্ক মোড
ব্লুটুথ বন্ধ করো                                      => turn off ব্লুটুথ
ওয়াই-ফাই অফ করো                                      => turn off ওয়াই-ফাই
ব্লুটুথ এবং ওয়াই-ফাই বন্ধ করো                         => turn off ব্লুটুথ | turn off ওয়াই-ফাই
হ্যালো টাইপ করো                                       => type "হ্যালো"
"হ্যালো পৃথিবী" টাইপ করো                               => type "হ্যালো পৃথিবী"
সার্চ বক্সে "বিড়াল ও কুকুর" টাইপ করো                  => type "বিড়াল ও কুকুর" into সার্চ বক্সে
মেসেজ ফিল্ডে হ্যালো লিখো                              => type "হ্যালো" into মেসেজ ফিল্ডে
হ্যালো টাইপ করো এবং Enter চাপো                        => type "হ্যালো" | press enter
নাম ফিল্ডে ক্লিক করো এবং এতে Ada টাইপ করো              => click নাম ফিল্ডে | type "Ada"
বিড়াল খুঁজুন                                         => search for "বিড়াল"
YouTube-এ বিড়াল সার্চ করো                            => go to https://www.youtube.com/results?search_query=%E0%A6%AC%E0%A6%BF%E0%A6%A1%E0%A6%BC%E0%A6%BE%E0%A6%B2
ইন্টারনেটে স্থানীয় মডেল খুঁজুন                         => go to https://duckduckgo.com/?q=%E0%A6%B8%E0%A7%8D%E0%A6%A5%E0%A6%BE%E0%A6%A8%E0%A7%80%E0%A6%AF%E0%A6%BC+%E0%A6%AE%E0%A6%A1%E0%A7%87%E0%A6%B2
এই পেজে ত্রুটি খুঁজুন                                 => search for "ত্রুটি" in page
নিচে স্ক্রল করো                                       => scroll down 5
একটু নিচে স্ক্রল করুন                                 => scroll down 3
উপরে একটু স্ক্রল করো                                  => scroll up 3
অনেক নিচে স্ক্রল করো                                  => scroll down 15
নিচে 3 বার স্ক্রল করো                                 => scroll down 15
নিচে 2 পেজ স্ক্রল করো                                 => scroll down 20
বামে স্ক্রল করো                                       => scroll left 5
ডানে স্ক্রল করো                                       => scroll right 5
একদম নিচে স্ক্রল করো                                  => scroll to the bottom
পেজের একদম উপরে যাও                                   => scroll to the top
রিভিউ পর্যন্ত স্ক্রল করো                               => scroll to রিভিউ
সাইডবারে নিচে স্ক্রল করো                              => scroll down 5 in সাইডবারে
ভলিউম 50% সেট করো                                     => set ভলিউম to "50"
সার্চ বক্স পরিষ্কার করো                               => clear সার্চ বক্স
পেছনে যাও                                             => go back
সামনে যাও                                             => go forward
কপি করো                                               => press mod+c
পেস্ট করো                                             => press mod+v
কাট করো                                               => press mod+x
আনডু করো                                              => press mod+z
সবকিছু সিলেক্ট করো                                    => press mod+a
সবকিছু সিলেক্ট করো এবং কপি করো                        => press mod+a | press mod+c
সেভ করো                                               => press Save or mod+s
নতুন ট্যাব খোলো                                       => press mod+t
এই ট্যাব বন্ধ করো                                     => press mod+w
পরের ট্যাবে যাও                                       => press ctrl+tab
আগের ট্যাবে যাও                                       => press ctrl+shift+tab
পেজ রিফ্রেশ করো                                       => press mod+r
উইন্ডো বন্ধ করো                                       => close the window
Firefox বন্ধ করো                                      => close Firefox
মেনু বন্ধ করো                                         => press esc
উইন্ডো মিনিমাইজ করো                                  => minimize the window
Firefox-এ সুইচ করো                                    => switch to Firefox
গোপনীয়তা ট্যাবে সুইচ করো                             => click গোপনীয়তা ট্যাবে
3 সেকেন্ড অপেক্ষা করো                                 => wait 3 seconds
৩ সেকেন্ড অপেক্ষা করো                                 => wait 3 seconds
2 মিনিট অপেক্ষা করুন                                  => wait 120 seconds
একটু অপেক্ষা করো                                      => wait
সেভ বাটন কোথায়?                                      => point at সেভ বাটন
সেভ বাটন দেখাও                                        => point at সেভ বাটন
সার্চ বক্স হাইলাইট করো                                => point at সার্চ বক্স
ভাষা কোথায় পরিবর্তন করবো?                            => point at ভাষা
"""

BENGALI_NONE = """
আজ আবহাওয়া কেমন?
সমুদ্র নিয়ে একটি কবিতা লিখো
আন্নাকে একটি ইমেইল লিখো
আমার নাম টাইপ করো
পাসওয়ার্ড টাইপ করো
এটা টাইপ করো
OK-এ ক্লিক করো না
সেটিংস খোলো না
বাটনে ক্লিক করো
এটা ক্লিক করো
সব চেকবক্সে ক্লিক করো
গতকাল সম্পাদনা করা ফাইল খোলো
যদি বক্স চেক করা থাকে তবে আনচেক করো
কম্পিউটার বন্ধ করো
খবর দেখাও
আমি কোথায়?
হ্যালো
ধন্যবাদ
সেটিংস
Word-এ হ্যালো লিখো
এতে হ্যালো টাইপ করো
এর পাশের বাটনে ক্লিক করো
"""

SWAHILI = """
fungua Mipangilio                                    => open Mipangilio
fungua mipangilio                                    => open mipangilio
fungua Mipangilio tafadhali                          => open Mipangilio
Tafadhali fungua Mipangilio.                         => open Mipangilio
fungua Firefox                                       => open Firefox
anzisha kikokotoo                                    => open kikokotoo
fungua example.com                                   => go to https://example.com
nenda kwenye example.com                             => go to https://example.com
fungua https://example.com/docs?a=1                  => go to https://example.com/docs?a=1
fungua Mipangilio, kisha bofya Mwonekano na washa hali ya giza => open Mipangilio | click Mwonekano | turn on hali ya giza
Fungua Mipangilio. Bofya Faragha. Rudi nyuma.        => open Mipangilio | click Faragha | go back
bofya Sawa                                           => click Sawa
bofya kwenye kitufe cha Hifadhi                      => click kitufe cha Hifadhi
gusa Endelea                                         => click Endelea
bofya Ijayo mara 3                                   => click Ijayo | click Ijayo | click Ijayo
bofya mara mbili report.txt                          => double click report.txt
bofya kulia eneo-kazi                                => right click eneo-kazi
bofya kulia report.txt na chagua Badili jina         => right click report.txt | select Badili jina
chagua Hifadhi kutoka kwenye menyu ya Faili          => click menyu ya Faili | click Hifadhi
bonyeza Enter                                        => press enter
bonyeza Ctrl+C                                       => press ctrl+c
bonyeza Ctrl na C                                    => press ctrl+c
bonyeza Ctrl + Shift + T                             => press ctrl+shift+t
bonyeza Tab mara 3                                   => press tab 3 times
bonyeza 7                                            => press 7
bonyeza kitufe cha Hifadhi                           => click kitufe cha Hifadhi
washa hali ya giza                                   => turn on hali ya giza
wezesha hali ya giza                                 => turn on hali ya giza
zima Bluetooth                                       => turn off Bluetooth
zima Wi-Fi na Bluetooth                              => turn off Wi-Fi | turn off Bluetooth
andika habari                                        => type "habari"
chapa habari dunia                                   => type "habari dunia"
andika "habari, dunia."                              => type "habari, dunia."
andika "paka na mbwa" kwenye kisanduku cha utafutaji => type "paka na mbwa" into kisanduku cha utafutaji
andika habari kwenye sehemu ya ujumbe                => type "habari" into sehemu ya ujumbe
andika habari na bonyeza Enter                       => type "habari" | press enter
bofya sehemu ya Jina na andika Ada ndani yake        => click sehemu ya Jina | type "Ada"
tafuta paka                                          => search for "paka"
tafuta paka kwenye YouTube                           => go to https://www.youtube.com/results?search_query=paka
tafuta modeli za ndani mtandaoni                     => go to https://duckduckgo.com/?q=modeli+za+ndani
tafuta hitilafu kwenye ukurasa huu                   => search for "hitilafu" in page
sogeza chini                                         => scroll down 5
sogeza chini kidogo                                  => scroll down 3
sogeza juu kidogo                                    => scroll up 3
sogeza chini sana                                    => scroll down 15
sogeza chini mara 3                                  => scroll down 15
sogeza chini kurasa 2                                => scroll down 20
sogeza kushoto                                       => scroll left 5
sogeza kulia                                         => scroll right 5
sogeza hadi mwisho                                   => scroll to the bottom
sogeza hadi mwanzo wa ukurasa                        => scroll to the top
sogeza hadi Maoni                                    => scroll to Maoni
sogeza chini kwenye upau wa pembeni                  => scroll down 5 in upau wa pembeni
weka sauti kuwa 50%                                  => set sauti to "50"
safisha kisanduku cha utafutaji                      => clear kisanduku cha utafutaji
rudi nyuma                                           => go back
nenda mbele                                          => go forward
nakili                                               => press mod+c
bandika                                              => press mod+v
kata                                                 => press mod+x
tendua                                               => press mod+z
chagua yote                                          => press mod+a
chagua yote na nakili                                => press mod+a | press mod+c
hifadhi                                              => press Save or mod+s
fungua kichupo kipya                                 => press mod+t
funga kichupo hiki                                   => press mod+w
kichupo kijacho                                      => press ctrl+tab
kichupo kilichopita                                  => press ctrl+shift+tab
pakia upya ukurasa                                   => press mod+r
funga dirisha                                        => close the window
funga Firefox                                        => close Firefox
funga menyu                                          => press esc
punguza dirisha                                      => minimize the window
hamia Firefox                                        => switch to Firefox
hamia kwenye kichupo cha Faragha                     => click kichupo cha Faragha
subiri sekunde 3                                     => wait 3 seconds
subiri dakika 2                                      => wait 120 seconds
subiri kidogo                                        => wait
kitufe cha Hifadhi kiko wapi?                        => point at kitufe cha Hifadhi
onyesha kitufe cha Hifadhi                           => point at kitufe cha Hifadhi
angazia kisanduku cha utafutaji                      => point at kisanduku cha utafutaji
"""

SWAHILI_NONE = """
Hali ya hewa ikoje leo?
andika shairi kuhusu bahari
andika barua pepe kwa Anna
andika jina langu
andika nenosiri
andika hii
usibofye Sawa
usifungue Mipangilio
bofya kitufe
bofya hiyo
bofya kila kisanduku
fungua faili la jana
kama kisanduku kimechaguliwa kiondoe
zima kompyuta
onyesha habari
niko wapi?
habari
asante
Mipangilio
andika habari katika Word
andika habari ndani yake
bofya kitufe kilicho karibu nayo
"""

TABLES = (
    ENGLISH,
    TURKISH,
    GERMAN,
    SPANISH,
    FRENCH,
    ITALIAN,
    PORTUGUESE,
    JAPANESE,
    CHINESE,
    HINDI,
    BENGALI,
    SWAHILI,
)
UNCLEAR = (
    ENGLISH_NONE,
    TURKISH_NONE,
    GERMAN_NONE,
    SPANISH_NONE,
    FRENCH_NONE,
    ITALIAN_NONE,
    PORTUGUESE_NONE,
    JAPANESE_NONE,
    CHINESE_NONE,
    HINDI_NONE,
    BENGALI_NONE,
    SWAHILI_NONE,
)
CASES = [
    tuple(part.strip() for part in line.split(" => "))
    for table in TABLES
    for line in table.strip().splitlines()
]
CASES += [(line, "None") for table in UNCLEAR for line in table.strip().splitlines()]


def plain(steps: list[Command] | None) -> str:
    return "None" if steps is None else " | ".join(str(step) for step in steps)


@pytest.mark.parametrize(("sentence", "expected"), CASES)
def test_sentence(sentence: str, expected: str) -> None:
    assert plain(parse(sentence)) == expected


def test_a_shortcut_after_a_click_may_be_a_menu_item() -> None:
    edit, copy = parse("click Edit, then Copy") or []
    assert (edit.target, copy.target, copy.keys) == ("Edit", "Copy", ("mod", "c"))
    assert (parse("copy that") or [])[0].target == ""


def test_private_characters_are_not_taken_for_hidden_text() -> None:
    assert plain(parse("click the \uf8ff menu")) == "click \uf8ff menu"  # the Apple logo
    assert parse("type \ue0b0 here") is None
    assert parse("type a \uf02c here") is None


def test_random_words_never_break_the_parser() -> None:
    words = [word for sentence, _ in CASES for word in sentence.split()]
    choose = random.Random(7)
    for _ in range(600):
        text = " ".join(choose.choices(words, k=choose.randint(1, 9)))
        for step in parse(text) or []:
            assert step.action in ACTIONS, text
            assert str(step).strip(), text


def test_the_parser_takes_no_noticeable_time() -> None:
    parse("open Settings")
    started = time.perf_counter()
    for sentence, _ in CASES:
        parse(sentence)
    assert (time.perf_counter() - started) / len(CASES) < 0.05


def test_a_long_chinese_request_takes_no_noticeable_time() -> None:
    unit, tail = "点击确定，", "嗯"
    parse(unit * 40 + tail)
    assert fastest(unit * 40 + tail) < fastest(unit * 10 + tail) * 10


def test_a_long_chinese_typing_request_takes_no_noticeable_time() -> None:
    unit = "在搜索框中输入你好，"
    assert parse(unit * 20 + "按住Shift") is None
    assert fastest(unit * 20 + "按住Shift") < fastest(unit * 5 + "按住Shift") * 10
    parse(unit * 20 + "嗯")
    assert fastest(unit * 20 + "嗯") < fastest(unit * 5 + "嗯") * 10


def fastest(text: str) -> float:
    """The fastest of five parses: a busy runner may pause, a slow parser is always slow."""
    parse("点击确定")
    times = []
    for _ in range(5):
        started = time.perf_counter()
        parse(text)
        times.append(time.perf_counter() - started)
    return min(times)


@pytest.mark.parametrize(
    "step",
    [
        "在搜索框中输入你好、",
        "在搜索框中输入你好,",
        "在搜索框中输入你好, ",
        "在搜索框中输入你好，",
        "在搜索框中输入你好然后",
        "在搜索框中输入你好，然后",
        "在搜索框中输入你好",
    ],
)
def test_chinese_typing_steps_take_no_noticeable_time(step: str) -> None:
    # 4x the steps must stay near 4x the time, not 2^k if every split were read again.
    # The ASCII comma also splits in the other eight languages, which read every part too.
    assert parse(step * 12 + "按住Shift") is None
    assert fastest(step * 12 + "按住Shift") < fastest(step * 3 + "按住Shift") * 10


def test_the_parser_keeps_nothing_between_requests() -> None:
    # A memo kept from an earlier parse() would make the timing tests above measure nothing.
    parse("在搜索框中输入你好," * 12 + "按住Shift")
    for code in LANGUAGES:
        assert not _language(code).memo
        assert not _language(code).folds


@pytest.mark.parametrize("pattern", LONG_KEYS)
def test_long_key_names_are_plain_words(pattern: str) -> None:
    # keys() skips them in a text without any of their letters, which needs words and no spaces
    # alone: no classes, escapes or other groups than (?:…).
    assert re.fullmatch(r"(?:\(\?:|[^\\\[\].*+{}^$(])*", pattern)
    assert not any(re.fullmatch(f"(?:{pattern})", " " * count) for count in range(6))


@pytest.mark.parametrize(
    ("sentence", "expected"),
    [
        ("افتح الإعدادات", "open الإعدادات"),
        (
            "من فضلك افتح الإعدادات، ثم انقر على المظهر ثم فعّل الوضع الداكن",
            "open الإعدادات | click المظهر | turn on الوضع الداكن",
        ),
        ("انقر على زر حفظ", "click زر حفظ"),
        ("انقر مرتين على صورة", "double click صورة"),
        ("اضغط كنترول + شيفت + T", "press ctrl+shift+t"),
        ("انقر بالزر الأيمن على حفظ", "right click حفظ"),
        ("اضغط على Ctrl+Shift+T", "press ctrl+shift+t"),
        ("عطّل البلوتوث", "turn off البلوتوث"),
        ("مرر لأسفل", "scroll down 5"),
        ("مرّر إلى الأعلى", "scroll up 5"),
        ("أشر إلى زر البحث", "point at زر البحث"),
        ('اكتب "مرحبًا، ثم افتح الملف!"', 'type "مرحبًا، ثم افتح الملف!"'),
        ('افتح "أعمال ٢٠٢٦"', "open أعمال ٢٠٢٦"),
        ("اكتب مرحبا", 'type "مرحبا"'),
        ("انقر فوق موافق", "click موافق"),
        ("عطّل البلوتوث والواي فاي", "turn off البلوتوث | turn off الواي فاي"),
    ],
)
def test_arabic_commands(sentence: str, expected: str) -> None:
    assert plain(parse(sentence)) == expected


@pytest.mark.parametrize(
    "sentence",
    [
        "هل تفتح الإعدادات؟",
        "افتح الإعدادات؟",
        "انقر على هذا",
        "افتح هذا الملف",
        "انقر على الزر المناسب",
        "انقر على ذلك الزر",
        "افتح الإعدادات بعد ذلك احذف كل شيء",
        "انقر على زر",
        "لا تفتح الملف",
        "افتح الإعدادات ثم لا تضغط على حفظ",
        "انقر على",
        "افتح الملف إذا وجدته",
        "افتح شيئًا",
        "افتح الإعدادات ثم",
        "افتح الملف أو الصورة",
        "اكتب قصيدة عن البحر",
        "افتح الإعدادات وامسح كل شيء",
        "اضغط على هذا",
        "انقر على زر حفظ ثم لا تغلق التطبيق",
        "اكتب اسم المستخدم",
        "اكتب كلمة المرور",
        "اكتب هذا النص",
        "اكتب شيئًا عن البحر",
        "اكتب مرحبا في مربع البحث",
        "اكتب مرحبا إلى أحمد",
        "اكتب بريد إلكتروني إلى المدير",
        "افتح الإعدادات واشرح لي الخيارات",
        "عطّل البلوتوث وفعّل الواي فاي",
    ],
)
def test_unclear_arabic(sentence: str) -> None:
    assert parse(sentence) is None
