"""Common Turkish given names. A capitalised word at the start of a sentence is only taken as a person if it is here
(mid-sentence capitals are names anyway); this keeps "Bütçe onayı ..." from becoming an owner called Bütçe."""

GIVEN_NAMES = frozenset(
    """
    Abdullah Ahmet Ali Alper Arda Atakan Ayhan Barış Batuhan Berk Berkay Bora Burak Can Caner Cem Cengiz Cihan Deniz
    Doğan Doruk Efe Emir Emre Enes Engin Erdem Erkan Ersin Eren Ertuğrul Faruk Fatih Ferhat Furkan Gökhan Gökay
    Hakan Halil Hamza Harun Hasan Hüseyin İbrahim İlker İsmail Kaan Kadir Kemal Kerem Koray Levent Mehmet Mert Metin
    Murat Mustafa Necati Oğuz Oğuzhan Okan Onur Orhan Osman Ozan Ömer Özgür Polat Ramazan Recep Rıza Salih Sami
    Selim Semih Serdar Serkan Sinan Süleyman Şahin Tarık Taylan Tolga Tuncay Tuna Uğur Umut Utku Volkan Yasin Yavuz
    Yiğit Yunus Yusuf Zafer Ahu Aleyna Asena Aslı Ayça Aylin Ayşe Bahar Başak Belgin Berna Beste Betül Burcu Buse
    Büşra Cansu Canan Ceren Damla Defne Derya Didem Dilara Dilek Duygu Ebru Ece Eda Ela Elif Emel Emine Esra Ezgi
    Fadime Fatma Feyza Filiz Gamze Gizem Gül Gülşen Hande Hatice Hilal Hülya Irmak Işıl İlayda İpek İrem Kübra Leyla
    Melek Melike Melis Meltem Merve Meryem Naz Nazlı Nehir Nesrin Nihan Nilay Nur Nurcan Özge Özlem Pelin Pınar
    Rabia Seda Selin Sena Serap Sevgi Sevim Sibel Simge Songül Sude Şule Tuba Tuğba Ümran Yağmur Yasemin Zehra
    Zeynep
    """.split()
)
