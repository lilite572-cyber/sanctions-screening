"""Common given names and surnames used to build negative benchmark queries.

Weighted towards the populations a Kazakhstan / CIS bank actually screens:
Kazakh, Russian, Uzbek, plus the Arabic and Persian names that dominate the
SDN list (those are the hard ones: they share tokens with listed people).
"""

FIRST = {
    "kazakh": "Nursultan Askar Arman Daniyar Yerlan Yerzhan Aidos Bauyrzhan Dauren Zhanibek "
    "Kanat Marat Nurlan Olzhas Sanzhar Timur Yerbol Azamat Dias Alibek Aigerim Aizhan "
    "Ainur Dana Gulnara Zhanna Kamila Madina Saule Togzhan Asel Dinara Aruzhan Moldir",
    "russian": "Aleksandr Aleksei Andrei Anton Artem Boris Vadim Viktor Vladimir Vladislav "
    "Gleb Denis Dmitrii Evgenii Egor Ilia Kirill Konstantin Maksim Nikita Oleg Pavel "
    "Roman Sergei Stanislav Iurii Anna Ekaterina Elena Irina Mariia Natalia Olga "
    "Svetlana Tatiana Iuliia Polina Kseniia Veronika Alina",
    "uzbek": "Bekzod Jasur Sherzod Otabek Ulugbek Sardor Akmal Bakhodir Dilshod Rustam "
    "Shakhzod Javlon Nodira Dilnoza Gulnoza Zarina Malika Shakhnoza",
    "arabic": "Ahmad Ali Hassan Hussein Khalid Omar Youssef Ibrahim Tariq Samir Walid "
    "Karim Faisal Hamza Bilal Nabil Rami Ziad Fatima Aisha Layla Mariam Noor Huda Rania",
    "persian": "Reza Mehdi Hossein Amir Babak Dariush Farhad Kian Navid Parviz Saeed "
    "Shahram Arash Behnam Kourosh Mahsa Maryam Neda Parisa Shirin Yasmin Leila",
    "english": "James John Robert Michael William David Richard Thomas Christopher Daniel "
    "Mary Patricia Jennifer Linda Elizabeth Susan Jessica Sarah Emily Emma",
    "turkish": "Mehmet Mustafa Emre Burak Murat Kemal Serkan Oguz Hakan Ayse Elif Zeynep Esra",
    "chinese": "Wei Jun Hao Lei Ming Jian Yong Tao Xin Li Na Jing Yan Fang Hui",
}

LAST = {
    "kazakh": "Nurlanov Abenov Akhmetov Bekov Dzhaksybekov Ermekov Zhakupov Iskakov "
    "Kassymov Mukhametov Nurmagambetov Omarov Sadykov Seitkali Suleimenov Tokayev "
    "Utepov Kenzhebayev Baimukhanov Zhumabayev Ospanov Saparov Tulegenov Amanzholov",
    "russian": "Smirnov Kuznetsov Popov Vasiliev Sokolov Mikhailov Novikov Fedorov Morozov "
    "Volkov Alekseev Lebedev Semenov Egorov Pavlov Kozlov Stepanov Nikolaev Orlov "
    "Andreev Makarov Zakharov Zaitsev Solovev Borisov Iakovlev Grigorev Romanov "
    "Vorobev Sergeev Frolov Belov Komarov Gusev Kiselev Tarasov Belousov",
    "uzbek": "Karimov Rakhimov Iusupov Tashkentov Abdullaev Ergashev Khodzhaev Mirzaev "
    "Nazarov Rashidov Sultanov Turgunov Umarov Yuldashev",
    "arabic": "Haddad Khoury Nasser Saleh Mansour Hamdan Darwish Abboud Farouk Jaber "
    "Khalil Masri Qasim Rahman Sabbagh Taha Yassin Zaki Bakri Hijazi",
    "persian": "Ahmadi Hosseini Karimi Mohammadi Rahimi Rostami Moradi Jafari Sadeghi "
    "Tehrani Kazemi Ebrahimi Hashemi Abbasi Safavi Esfahani Farahani Ghasemi",
    "english": "Smith Johnson Williams Brown Jones Miller Davis Wilson Anderson Taylor "
    "Thomas Moore Jackson Martin Lee Thompson White Harris Clark Lewis",
    "turkish": "Yilmaz Kaya Demir Sahin Celik Yildiz Ozturk Aydin Arslan Dogan Koc Kurt",
    "chinese": "Wang Zhang Liu Chen Yang Huang Zhao Wu Zhou Xu Sun Ma Zhu Hu Guo",
}

# Cultures whose names a CIS bank usually receives in Cyrillic.
CYRILLIC_CULTURES = {"kazakh", "russian", "uzbek"}

FIRST = {c: v.split() for c, v in FIRST.items()}
LAST = {c: v.split() for c, v in LAST.items()}
