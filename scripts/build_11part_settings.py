# -*- coding: utf-8 -*-
import json, math
from pathlib import Path

# 参考像素 -> 世界坐标的分段插值（世界坐标由 4x6 标定网格反解 + 干净正面图读数得到）
Y_TABLE=[(0,1.50),(70,1.36),(178,1.10),(190,1.03),(200,1.00),(268,0.90),
         (458,0.55),(850,-0.39),(1120,-1.20),(1441,-1.42),(1557,-1.47)]
X_TABLE=[(70,0.09),(190,0.02),(268,-0.06),(458,-0.10),(850,-0.18),(1120,-0.25),
         (1441,-0.30),(1557,-0.31)]
X_SCALE=0.00265   # 世界单位 / 参考像素

def interp(tab,v):
    if v<=tab[0][0]: return tab[0][1]
    if v>=tab[-1][0]: return tab[-1][1]
    for (a,fa),(b,fb) in zip(tab,tab[1:]):
        if a<=v<=b: return fa+(fb-fa)*(v-a)/(b-a)

def world(px,py,z):
    return [round(interp(X_TABLE,px)+(px-247)*X_SCALE,3), round(interp(Y_TABLE,py),3), z]

PARTS=[
 # key, 面, 中文名, 英文名, 中文详解, 英文详解, 参考px, 参考py, z, 相机y, 相机z符号
 ("head","front","琴头","Head","琴头多做成形如祥云的如意头，取如意吉祥之意，也承托四根弦轴。燕尾头、凤尾头、龙头等形制亦见于传统琵琶。","The head is usually carved as a jade-like ruyi cloud, a Chinese emblem of good fortune, and frames the four pegs. Swallow-tail, phoenix-tail and dragon forms appear on older instruments.",247,70,-0.1,0.9,+1),
 ("pegs_f","front","弦轴","Tuning pegs","弦轴又称轸子，四根分别系子弦、中弦、老弦、缠弦。转轴调弦，正是《琵琶行》里转轴拨弦三两声的那一步；传统用料为牛角或红木，须韧性适中。","Also called zhenzi, the four pegs tension the zi, zhong, lao and chan strings. Turning them is the act described in Bai Juyi's Tang poem Pipa Xing. Horn and hardwood are the traditional materials.",140,190,-0.1,0.9,+1),
 ("nut","front","山口","Nut","山口在第一相之上，刻四道弦槽安放琴弦，是空弦振动的起点。古人以山喻其高、以口喻其纳弦，一个名字说尽了它的位置与用处。","Above the first xiang, the nut carries four grooves that fix the speaking length of each open string. Its Chinese name means mountain mouth, describing both its height and its role.",253,268,-0.1,0.75,+1),
 ("xiang","front","相","Xiang","相是琴颈上部六个按音音位，相邻两音相隔半音，多用牛角、象牙或红木制成。明代朱载堉最早用数学阐明十二平均律，今日琵琶相与品的排布正沿这一律制。","Six xiang bars on the upper neck, a semitone apart, are cut from horn, ivory or hardwood. The Ming scholar Zhu Zaiyu gave the first mathematical account of equal temperament, the system behind the modern Pipa's layout.",247,458,-0.1,0.45,+1),
 ("pin","front","品","Pin","品是音箱上的二十四个按音音位，竹制，相邻两品为半音。白居易写大弦嘈嘈如急雨、小弦切切如私语，音阶就落在一根根竹品之间。","Twenty-four bamboo frets run down the body, each a semitone from the next. Bai Juyi heard the loud strings like sudden rain and the soft ones like whispering across just such a scale.",247,850,-0.1,0.30,+1),
 ("soundboard","front","面板","Soundboard","面板多用桐木，与背板合抱成梨形音箱，把琴弦的振动送向空中。琵琶二字与果名枇杷同音，梨形琴身取的正是果实圆满的意象。","A paulownia soundboard joins the hardwood back into a pear-shaped resonator and radiates the strings. The instrument's name shares its sound with the loquat, whose rounded form the body echoes.",300,1120,-0.1,-0.35,+1),
 ("bridge","front","覆手","Bridge","覆手在面板下端，承托四根琴弦并把振动传入琴面。转轴拨弦三两声，未成曲调先有情，拨弦处正在这覆手之上。","The bridge sits low on the soundboard, carrying the strings and passing their vibration into the wood. It is here that the first notes of Pipa Xing are struck.",247,1441,-0.1,-0.35,+1),
 ("pegs_b","back","弦轴","Tuning pegs","从背面可见四根弦轴左右各二，穿过琴头咬住弦孔。传统做法不靠金属螺杆，而用木轴的锥度自锁，调准后不易走音。","From behind, four pegs pass through the head in two pairs. Traditional pegs lock by their taper rather than by a screw, holding the tuning once it is set.",350,200,-0.62,0.9,-1),
 ("phoenix","back","凤凰台","Phoenix platform","凤凰台在琴头后方，又名琴枕，常刻制作者姓名与制作年月，是传统器物的款识。凤为祥瑞之鸟，此名取凤鸣岐山的吉意；用料有红木、牛角与骨制品。","Behind the head, the phoenix platform records the maker's name and date, continuing the Chinese tradition of inscriptions. The phoenix is an auspicious bird whose song was said to herald good times. Hardwood, horn and bone are used.",247,178,-0.62,0.9,-1),
 ("back","back","背板","Back","背板多用紫檀、红木等硬木，取整木剖成半瓢形，与面板粘合为共鸣箱。木纹如流水行云，是琵琶音色温厚的来处。","Cut from a single piece of dense hardwood, the back is hollowed into a half-gourd and joined to the soundboard. Its flowing grain helps give the Pipa its warm tone.",247,1120,-0.62,-0.35,-1),
 ("body","side","琴腹","Body","琴腹由面板、背板与侧板围成梨形共鸣腔，侧板厚约数厘米，让音量与余韵得以生长。古人称琴身为半瓢，指的正是这中空如瓢的形制。","The body is a pear-shaped cavity closed by the soundboard, back and ribs. A few centimetres deep, it lets the strings bloom. Classical texts call the shape a half gourd.",247,1120,-0.35,-0.35,0),
]

s=json.load(open('/tmp/pipa-playcanvas/pipa-settings-final-min.json'))
s['version']=2
s['hasStartPose']=True
s['cameras']=[{'initial':{'position':[0.15,0.20,-7.2],'target':[0.15,0.20,-0.35],'fov':35}}]
anns=[]
for key,face,zh,en,zhd,end,px,py,z,camy,camsign in PARTS:
    p=world(px,py,z)
    if camsign==0:
        cam={'position':[6.2,camy+0.1,-0.35],'target':[p[0],camy,-0.35],'fov':40}
    else:
        cam={'position':[p[0],camy+0.1,6.2*camsign],'target':[p[0],camy,-0.35],'fov':40}
    anns.append({'position':p,'title':zh,'text':zhd,'camera':{'initial':cam},
                 'extras':{'key':key,'face':face,'enName':en,'enDetail':end}})
s['annotations']=anns
json.dump(s,open('/tmp/pipa-playcanvas/settings-11.json','w'),ensure_ascii=False,indent=1)
print('annotations:',len(anns))
for a in anns:
    print(a['extras']['key'], a['extras']['face'], a['position'], 'cam', a['camera']['initial']['position'])
