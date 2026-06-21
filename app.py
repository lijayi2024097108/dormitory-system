"""
宿舍门禁管理系统 - Web 应用
Dormitory Access Control Management System
基于 Flask + SQLite，实现全部 9 张数据表的完整 CRUD 和业务功能
"""
import os
import sqlite3
from datetime import datetime, timedelta
from functools import wraps

from flask import Flask, g, render_template, request, redirect, url_for, flash, jsonify, session

# ---------------------------------------------------------------------------
# App factory
# ---------------------------------------------------------------------------
app = Flask(__name__)
app.secret_key = 'dorm_access_ctrl_secret_2024'
DATABASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dormitory.db')


@app.template_filter('replace_page')
def replace_page(args, new_page):
    """Jinja2 分页过滤器：替换 URL 中的 page 参数"""
    if args is None:
        return f'page={new_page}'
    # request.args is ImmutableMultiDict
    d = dict(args)
    d['page'] = str(new_page)
    return '&'.join(f'{k}={v}' for k, v in d.items())


def get_db():
    """获取数据库连接"""
    if 'db' not in g:
        g.db = sqlite3.connect(DATABASE, detect_types=sqlite3.PARSE_DECLTYPES)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exception):
    db = g.pop('db', None)
    if db is not None:
        db.close()


def init_db():
    """初始化数据库：建表 + 插入示例数据"""
    db = get_db()
    cursor = db.cursor()

    # =====================================================================
    # 1. 楼栋信息表 building
    # =====================================================================
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS building (
            b_id        VARCHAR(20) PRIMARY KEY,
            b_name      VARCHAR(50) NOT NULL,
            b_area      VARCHAR(50) NOT NULL,
            b_totalfloor INT NOT NULL,
            st_id       VARCHAR(20),
            b_status    TINYINT DEFAULT 1
        )
    ''')

    # =====================================================================
    # 2. 宿舍房间表 dormitory
    # =====================================================================
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS dormitory (
            r_id    VARCHAR(20) PRIMARY KEY,
            b_id    VARCHAR(20) NOT NULL,
            r_num   VARCHAR(10) NOT NULL,
            r_type  VARCHAR(20) NOT NULL,
            r_max   INT NOT NULL,
            r_now   INT DEFAULT 0,
            r_floor INT NOT NULL,
            r_status TINYINT DEFAULT 1,
            FOREIGN KEY (b_id) REFERENCES building(b_id)
        )
    ''')

    # =====================================================================
    # 3. 宿管信息表 dormitory_admin
    # =====================================================================
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS dormitory_admin (
            st_id       VARCHAR(20) PRIMARY KEY,
            st_name     VARCHAR(50) NOT NULL,
            st_sex      CHAR(2) DEFAULT '女',
            st_phone    VARCHAR(11) NOT NULL UNIQUE,
            st_idcard   VARCHAR(18) UNIQUE,
            st_account  VARCHAR(30) NOT NULL UNIQUE,
            st_pwd      VARCHAR(100) NOT NULL,
            st_status   TINYINT DEFAULT 1,
            st_createtime DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # =====================================================================
    # 4. 门禁设备表 access_device
    # =====================================================================
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS access_device (
            d_id         VARCHAR(30) PRIMARY KEY,
            d_name       VARCHAR(100) NOT NULL,
            b_id         VARCHAR(20) NOT NULL,
            d_location   VARCHAR(100) NOT NULL,
            d_type       VARCHAR(20) NOT NULL,
            d_status     TINYINT DEFAULT 1,
            d_installtime DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (b_id) REFERENCES building(b_id)
        )
    ''')

    # =====================================================================
    # 5. 学生信息表 student
    # =====================================================================
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS student (
            s_id         VARCHAR(20) PRIMARY KEY,
            s_name       VARCHAR(50) NOT NULL,
            s_sex        CHAR(2) DEFAULT '女',
            s_college    VARCHAR(100) NOT NULL,
            s_major      VARCHAR(100) NOT NULL,
            s_phone      VARCHAR(11) NOT NULL UNIQUE,
            s_idcard     VARCHAR(18) UNIQUE,
            r_id         VARCHAR(20) NOT NULL,
            s_status     TINYINT DEFAULT 1,
            s_createtime DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (r_id) REFERENCES dormitory(r_id)
        )
    ''')

    # =====================================================================
    # 6. 进出记录表 access_record
    # =====================================================================
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS access_record (
            rec_id    INTEGER PRIMARY KEY AUTOINCREMENT,
            u_id      VARCHAR(20) NOT NULL,
            u_type    VARCHAR(20) NOT NULL,
            d_id      VARCHAR(30) NOT NULL,
            rec_time  DATETIME DEFAULT CURRENT_TIMESTAMP,
            rec_inout VARCHAR(10) NOT NULL,
            rec_state TINYINT DEFAULT 1,
            FOREIGN KEY (d_id) REFERENCES access_device(d_id)
        )
    ''')

    # =====================================================================
    # 7. 访客信息表 visitor
    # =====================================================================
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS visitor (
            v_id       VARCHAR(20) PRIMARY KEY,
            s_id       VARCHAR(20) NOT NULL,
            v_name     VARCHAR(50) NOT NULL,
            v_phone    VARCHAR(11) NOT NULL,
            v_idcard   VARCHAR(18) UNIQUE,
            v_purpose  VARCHAR(200) NOT NULL,
            v_intime   DATETIME DEFAULT CURRENT_TIMESTAMP,
            v_outtime  DATETIME,
            v_status   TINYINT DEFAULT 1,
            FOREIGN KEY (s_id) REFERENCES student(s_id)
        )
    ''')

    # =====================================================================
    # 8. 临时权限表 temp_permission
    # =====================================================================
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS temp_permission (
            p_id         VARCHAR(20) PRIMARY KEY,
            u_id         VARCHAR(20) NOT NULL,
            u_type       VARCHAR(20) NOT NULL,
            d_id         VARCHAR(30) NOT NULL,
            p_starttime  DATETIME NOT NULL,
            p_endtime    DATETIME NOT NULL,
            st_id        VARCHAR(20) NOT NULL,
            p_createtime DATETIME DEFAULT CURRENT_TIMESTAMP,
            p_status     TINYINT DEFAULT 1,
            FOREIGN KEY (d_id) REFERENCES access_device(d_id),
            FOREIGN KEY (st_id) REFERENCES dormitory_admin(st_id)
        )
    ''')

    # =====================================================================
    # 9. 报警记录表 alarm_record
    # =====================================================================
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS alarm_record (
            a_id      INTEGER PRIMARY KEY AUTOINCREMENT,
            d_id      VARCHAR(30) NOT NULL,
            u_id      VARCHAR(20) NOT NULL,
            a_type    VARCHAR(50) NOT NULL,
            a_time    DATETIME DEFAULT CURRENT_TIMESTAMP,
            a_level   TINYINT NOT NULL,
            a_handle  TINYINT DEFAULT 0,
            deal_stid VARCHAR(20),
            deal_time DATETIME,
            a_remark  VARCHAR(500),
            FOREIGN KEY (d_id) REFERENCES access_device(d_id)
        )
    ''')

    # =====================================================================
    # 插入示例数据（仅在空表时）
    # =====================================================================

    # --- building (6栋楼) ---
    if cursor.execute("SELECT COUNT(*) FROM building").fetchone()[0] == 0:
        cursor.executemany(
            "INSERT INTO building (b_id, b_name, b_area, b_totalfloor, b_status) VALUES (?,?,?,?,?)",
            [
                ('B001', '1号学生公寓', '东校区', 6, 1),
                ('B002', '2号学生公寓', '东校区', 6, 1),
                ('B003', '3号学生公寓', '西校区', 7, 1),
                ('B004', '4号学生公寓', '西校区', 7, 1),
                ('B005', '研究生公寓A栋', '北校区', 12, 1),
                ('B006', '留学生公寓', '南校区', 8, 1),
            ]
        )

    # --- dormitory_admin (8位宿管) ---
    if cursor.execute("SELECT COUNT(*) FROM dormitory_admin").fetchone()[0] == 0:
        cursor.executemany(
            "INSERT INTO dormitory_admin (st_id, st_name, st_sex, st_phone, st_idcard, st_account, st_pwd, st_status) VALUES (?,?,?,?,?,?,?,?)",
            [
                ('ST001', '李芳', '女', '13800001001', '320101198505061234', 'lifang', 'e10adc3949ba59abbe56e057f20f883e', 1),
                ('ST002', '王刚', '男', '13800001002', '320101199003151235', 'wanggang', 'e10adc3949ba59abbe56e057f20f883e', 1),
                ('ST003', '张红', '女', '13800001003', '320101198812071236', 'zhanghong', 'e10adc3949ba59abbe56e057f20f883e', 1),
                ('ST004', '陈志强', '男', '13800001004', '320101199205202237', 'chenzq', 'e10adc3949ba59abbe56e057f20f883e', 1),
                ('ST005', '刘美玲', '女', '13800001005', '320101199308112238', 'liuml', 'e10adc3949ba59abbe56e057f20f883e', 1),
                ('ST006', '赵大伟', '男', '13800001006', '320101198307012239', 'zhaodw', 'e10adc3949ba59abbe56e057f20f883e', 1),
                ('ST007', '周晓燕', '女', '13800001007', '320101199506282240', 'zhouxiaoy', 'e10adc3949ba59abbe56e057f20f883e', 1),
                ('ST008', '钱明', '男', '13800001008', '320101198910152241', 'qianming', 'e10adc3949ba59abbe56e057f20f883e', 0),
            ]
        )

    # --- dormitory (36间宿舍) ---
    if cursor.execute("SELECT COUNT(*) FROM dormitory").fetchone()[0] == 0:
        dorm_data = []
        for b_id, b_name, floors, rooms_per_floor in [
            ('B001', '1号学生公寓', 6, 6),
            ('B002', '2号学生公寓', 6, 6),
            ('B003', '3号学生公寓', 7, 4),
            ('B004', '4号学生公寓', 7, 4),
            ('B005', '研究生公寓A栋', 6, 3),
            ('B006', '留学生公寓', 4, 2),
        ]:
            types = ['四人间', '六人间', '双人间', '单人间']
            idx = 0
            for floor in range(1, floors + 1):
                for room_idx in range(1, rooms_per_floor + 1):
                    r_id = f'{b_id}R{floor:02d}{room_idx:02d}'
                    r_num = f'{floor:02d}{room_idx:02d}'
                    r_type = types[(floor + room_idx) % 4]
                    r_max = {'单人间': 1, '双人间': 2, '四人间': 4, '六人间': 6}[r_type]
                    r_now = r_max if room_idx <= rooms_per_floor - 1 else max(0, r_max - 1)
                    r_floor = floor
                    r_status = 1 if room_idx <= rooms_per_floor - 1 else (0 if b_id == 'B005' else 1)
                    dorm_data.append((r_id, b_id, r_num, r_type, r_max, r_now, r_floor, r_status))
        cursor.executemany(
            "INSERT INTO dormitory (r_id, b_id, r_num, r_type, r_max, r_now, r_floor, r_status) VALUES (?,?,?,?,?,?,?,?)",
            dorm_data
        )

    # --- access_device (14台设备) ---
    if cursor.execute("SELECT COUNT(*) FROM access_device").fetchone()[0] == 0:
        cursor.executemany(
            "INSERT INTO access_device (d_id, d_name, b_id, d_location, d_type, d_status) VALUES (?,?,?,?,?,?)",
            [
                ('D001', '1号公寓东门闸机', 'B001', '1号公寓东侧一楼入口', '闸机', 1),
                ('D002', '1号公寓西门读卡器', 'B001', '1号公寓西侧一楼入口', '读卡器', 1),
                ('D003', '2号公寓大门闸机', 'B002', '2号公寓一楼正门', '闸机', 1),
                ('D004', '2号公寓侧门人脸识别', 'B002', '2号公寓南侧消防通道', '人脸识别', 1),
                ('D005', '3号公寓人脸识别', 'B003', '3号公寓一楼入口', '人脸识别', 1),
                ('D006', '3号公寓北门闸机', 'B003', '3号公寓北侧入口', '闸机', 0),
                ('D007', '4号公寓大门闸机', 'B004', '4号公寓一楼正门', '闸机', 1),
                ('D008', '4号公寓梯控设备', 'B004', '4号公寓电梯间', '梯控', 1),
                ('D009', '研究生公寓A正门闸机', 'B005', '研究生公寓A一楼大堂', '闸机', 1),
                ('D010', '研究生公寓A梯控', 'B005', '研究生公寓A电梯', '梯控', 1),
                ('D011', '研究生公寓A侧门读卡器', 'B005', '研究生公寓A地下车库入口', '读卡器', 0),
                ('D012', '留学生公寓大门闸机', 'B006', '留学生公寓一楼入口', '闸机', 1),
                ('D013', '留学生公寓电梯梯控', 'B006', '留学生公寓电梯', '梯控', 1),
                ('D014', '东校区总控门禁', 'B001', '东校区宿舍区大门口', '门禁控制器', 1),
            ]
        )

    # --- student (程序化生成，填满85%入住率) ---
    if cursor.execute("SELECT COUNT(*) FROM student").fetchone()[0] == 0:
        import random as _random
        _random.seed(123)

        # 姓名库
        surnames_m = ['张','李','王','赵','刘','陈','杨','黄','周','吴','徐','孙','胡','朱','高','林','何','郭','马','罗','梁','宋','郑','谢','韩','唐','冯','于','董','萧','程','曹','袁','邓','许','傅','沈','曾','彭','吕','苏','卢','蒋','蔡','贾','丁','魏','薛','叶','阎','余','潘','杜','戴','夏','钟','汪','田','任','姜','范','方','石','姚','谭','廖','邹','熊','金','陆','郝','孔','白','崔','康','毛','邱','秦','江','史','顾','侯','邵','孟','龙','万','段','雷','钱','汤','尹','易','常','武','乔','贺','赖','龚','文']
        surnames_f = ['王','李','张','刘','陈','杨','赵','黄','周','吴','徐','孙','马','胡','朱','郭','何','林','高','罗','郑','梁','谢','宋','唐','韩','曹','许','邓','萧','冯','曾','程','蔡','彭','潘','袁','于','董','余','苏','叶','吕','魏','蒋','田','杜','丁','沈','姜','范','江','傅','钟','卢','汪','戴','崔','任','陆','廖','姚','方','金','邱','夏','谭','韦','贾','邹','石','熊','孟','秦','阎','薛','侯','雷','白','龙','段','郝','孔','邵','史','毛','常','万','顾','赖','武','康','贺','严','尹','钱','施','牛','洪','龚']
        given_m = ['伟','强','磊','军','勇','杰','涛','明','辉','鹏','浩','峰','超','波','斌','刚','平','亮','飞','龙','文','华','俊','志','健','博','宁','帅','阳','旭','昊','岩','晨','翔','毅','睿','琛','鑫','森','彬','霖','然','恒','威','彦','奕','哲','诚','远','毅','柏','源','航','锐','剑','镇','松','川','海','洲','达','立','威','邦']
        given_f = ['芳','敏','静','丽','婷','雪','玲','萍','秀','娟','艳','燕','红','霞','梅','兰','洁','莉','英','慧','云','娜','倩','怡','佳','琳','瑶','莹','蓉','欣','君','颖','文','丹','琴','欢','颖','蕾','薇','月','馨','悦','晶','涵','萱','晴','丝','雯','洋','淇','婉','若','彤','宁','瑜','萌','熙','梓']

        colleges = ['计算机学院','信息学院','外国语学院','经管学院','机械学院','电气学院','艺术学院','数学学院','材料学院','土木学院','化工学院','物理学院']
        majors = {
            '计算机学院': ['软件工程','计算机科学','人工智能','网络工程','信息安全','数据科学'],
            '信息学院': ['电子信息','通信工程','物联网','微电子','光电信息'],
            '外国语学院': ['英语','日语','法语','德语','翻译'],
            '经管学院': ['会计学','工商管理','金融学','经济学','市场营销','人力资源'],
            '机械学院': ['机械工程','车辆工程','工业设计','材料成型'],
            '电气学院': ['自动化','电气工程','测控技术','智能电网'],
            '艺术学院': ['设计学','美术学','动画','数字媒体'],
            '数学学院': ['数学与应用数学','统计学','信息计算'],
            '材料学院': ['材料科学','高分子','新能源材料'],
            '土木学院': ['土木工程','建筑学','给排水','工程管理'],
            '化工学院': ['化学工程','制药工程','应用化学'],
            '物理学院': ['物理学','光学工程','应用物理'],
        }

        # 1) 获取所有启用的宿舍房间及其容量
        rooms = cursor.execute(
            "SELECT r_id, b_id, r_type, r_max, r_floor FROM dormitory WHERE r_status=1 ORDER BY b_id, r_floor, r_id"
        ).fetchall()

        # 2) 为每个房间以 85% ± 5% 的入住率填充学生
        students = []
        global_sid = 2020001  # 全局递增学号，避免跨楼栋冲突
        phone_seq = 13900000001

        for r in rooms:
            r_id, b_id, r_type, r_max, r_floor = r['r_id'], r['b_id'], r['r_type'], r['r_max'], r['r_floor']
            # 目标入住数：85%房间满员，15%少1人（保证入住率>80%）
            if _random.random() < 0.85:
                target = r_max  # 满员
            else:
                target = r_max - 1 if r_max >= 2 else r_max  # 少1人（单人间除外）
            target = min(target, r_max)  # 绝不超过 r_max

            for i in range(target):
                sid = str(global_sid)
                global_sid += 1
                # 名字
                is_male = _random.random() > 0.45  # 55%男 45%女
                if is_male:
                    name = _random.choice(surnames_m) + _random.choice(given_m)
                    sex = '男'
                else:
                    name = _random.choice(surnames_f) + _random.choice(given_f)
                    sex = '女'
                college = _random.choice(colleges)
                major = _random.choice(majors[college])
                phone = str(phone_seq)
                phone_seq += 1
                idcard = f'320101{_random.randint(2000,2005):04d}{_random.randint(1,12):02d}{_random.randint(1,28):02d}{_random.randint(1000,9999)}'
                students.append((sid, name, sex, college, major, phone, idcard, r_id, 1))

        # 3) 额外添加一些退学/离校的学生 (status=0)
        out_count = min(15, len(students))
        out_indices = _random.sample(range(len(students)), out_count)
        for idx in out_indices:
            s = list(students[idx])
            s[-1] = 0  # s_status = 0
            students[idx] = tuple(s)

        cursor.executemany(
            "INSERT INTO student (s_id, s_name, s_sex, s_college, s_major, s_phone, s_idcard, r_id, s_status) VALUES (?,?,?,?,?,?,?,?,?)",
            students
        )

    # --- access_record (100+ 条通行记录，跨14天) ---
    if cursor.execute("SELECT COUNT(*) FROM access_record").fetchone()[0] == 0:
        import random
        random.seed(42)
        now = datetime.now()
        records = []
        student_ids = [s[0] for s in students[:200] if s[-1] == 1]  # 取前200名在校生
        devices_in = ['D001', 'D003', 'D005', 'D007', 'D009', 'D012', 'D014']
        devices_out = ['D001', 'D002', 'D003', 'D004', 'D005', 'D007', 'D008', 'D009', 'D012', 'D013']
        all_devices = list(set(devices_in + devices_out))

        for day_offset in range(14, -1, -1):
            day_base = now - timedelta(days=day_offset)
            daily_count = random.randint(15, 40)  # 每天15-40条记录
            for _ in range(daily_count):
                uid = random.choice(student_ids)
                utype = 'student'
                did = random.choice(all_devices)
                inout = '进' if did in devices_in else random.choice(['进', '出'])
                hour = random.randint(6, 23)
                minute = random.randint(0, 59)
                t = day_base.replace(hour=hour, minute=minute, second=0, microsecond=0)
                if t > now:
                    t = now - timedelta(minutes=random.randint(1, 60))
                rec_state = 1 if random.random() > 0.03 else 0
                records.append((uid, utype, did, t.strftime('%Y-%m-%d %H:%M:%S'), inout, rec_state))

        # Add some visitor records and admin records
        for _ in range(15):
            uid = f'V{random.randint(1, 10):03d}'
            utype = 'visitor'
            did = random.choice(all_devices)
            inout = random.choice(['进', '出'])
            t = now - timedelta(days=random.randint(0, 7), hours=random.randint(0, 23))
            records.append((uid, utype, did, t.strftime('%Y-%m-%d %H:%M:%S'), inout, 1))

        for _ in range(10):
            uid = f'ST00{random.randint(1, 7)}'
            utype = 'admin'
            did = random.choice(all_devices)
            inout = random.choice(['进', '出'])
            t = now - timedelta(days=random.randint(0, 7), hours=random.randint(0, 23))
            records.append((uid, utype, did, t.strftime('%Y-%m-%d %H:%M:%S'), inout, 1))

        records.sort(key=lambda x: x[3], reverse=True)
        cursor.executemany(
            "INSERT INTO access_record (u_id, u_type, d_id, rec_time, rec_inout, rec_state) VALUES (?,?,?,?,?,?)",
            records
        )

    # --- visitor (动态生成，引用真实学生ID) ---
    if cursor.execute("SELECT COUNT(*) FROM visitor").fetchone()[0] == 0:
        import random as _r2
        _r2.seed(456)
        now = datetime.now()
        # 取20个不同的在校学生ID
        valid_sids = [r[0] for r in cursor.execute(
            "SELECT s_id FROM student WHERE s_status=1 ORDER BY RANDOM() LIMIT 30"
        ).fetchall()]
        visitor_names_m = ['刘建国','赵建国','王磊','孙先生','马工程师','郑同学','周教授','李老师','张先生','杨经理']
        visitor_names_f = ['陈美丽','吴老师','陈芳','李明华','张艺','赵阿姨','钱女士','冯女士','孙阿姨','黄小姐']
        purposes = ['探望亲友','送生活用品','学术交流','学业指导','送材料','探访朋友','家长探望','社团活动','送衣物','科研讨论','项目合作','送证书','学习交流','家长会','朋友聚会']
        visitors = []
        for i in range(18):
            vid = f'V{i+1:03d}'
            sid = valid_sids[i % len(valid_sids)]
            is_male = _r2.random() > 0.5
            vname = _r2.choice(visitor_names_m if is_male else visitor_names_f)
            vphone = f'1360000{i+2001:04d}'[-11:]
            vidcard = f'320101{_r2.randint(1970,2000):04d}{_r2.randint(1,12):02d}{_r2.randint(1,28):02d}{_r2.randint(1000,9999)}'
            purpose = _r2.choice(purposes)
            intime = (now - timedelta(days=_r2.randint(0,7), hours=_r2.randint(0,23))).strftime('%Y-%m-%d %H:%M:%S')
            outtime = (now - timedelta(days=_r2.randint(0,7), hours=_r2.randint(0,23))).strftime('%Y-%m-%d %H:%M:%S') if _r2.random() > 0.35 else None
            vstatus = 0 if outtime else 1
            visitors.append((vid, sid, vname, vphone, vidcard, purpose, intime, outtime, vstatus))
        cursor.executemany(
            "INSERT INTO visitor (v_id, s_id, v_name, v_phone, v_idcard, v_purpose, v_intime, v_outtime, v_status) VALUES (?,?,?,?,?,?,?,?,?)",
            visitors
        )

    # --- temp_permission (动态生成) ---
    if cursor.execute("SELECT COUNT(*) FROM temp_permission").fetchone()[0] == 0:
        import random as _r3
        _r3.seed(789)
        now = datetime.now()
        visitor_ids = [r[0] for r in cursor.execute("SELECT v_id FROM visitor LIMIT 10").fetchall()]
        student_ids = [r[0] for r in cursor.execute("SELECT s_id FROM student WHERE s_status=1 LIMIT 5").fetchall()]
        device_ids = [r[0] for r in cursor.execute("SELECT d_id FROM access_device LIMIT 8").fetchall()]
        st_ids = [r[0] for r in cursor.execute("SELECT st_id FROM dormitory_admin WHERE st_status=1").fetchall()]
        perms = []
        for i in range(12):
            pid = f'P{i+1:03d}'
            uid = _r3.choice(visitor_ids if i < 8 else student_ids)
            utype = 'visitor' if uid.startswith('V') else 'student'
            did = _r3.choice(device_ids)
            stid = _r3.choice(st_ids)
            start = now - timedelta(days=_r3.randint(0,7), hours=_r3.randint(0,23))
            end = now + timedelta(days=_r3.randint(1,14))
            pstatus = 1 if end > now else 0
            perms.append((pid, uid, utype, did,
                         start.strftime('%Y-%m-%d %H:%M:%S'),
                         end.strftime('%Y-%m-%d %H:%M:%S'),
                         stid, pstatus))
        cursor.executemany(
            "INSERT INTO temp_permission (p_id, u_id, u_type, d_id, p_starttime, p_endtime, st_id, p_status) VALUES (?,?,?,?,?,?,?,?)",
            perms
        )

    # --- alarm_record (动态生成) ---
    if cursor.execute("SELECT COUNT(*) FROM alarm_record").fetchone()[0] == 0:
        import random as _r4
        _r4.seed(321)
        now = datetime.now()
        device_ids = [r[0] for r in cursor.execute("SELECT d_id FROM access_device").fetchall()]
        student_ids = [r[0] for r in cursor.execute("SELECT s_id FROM student LIMIT 20").fetchall()]
        st_ids = [r[0] for r in cursor.execute("SELECT st_id FROM dormitory_admin WHERE st_status=1").fetchall()]
        alarm_types = ['非法闯入','权限过期','设备故障','尾随进入','门未关闭','强制开门','火警触发','其他异常']
        remarks_pool = ['需进一步核查','已确认为误报','监控待查','已报修','安保已到场','通知辅导员','学生主动报备','系统自动检测']
        alarms = []
        for i in range(18):
            did = _r4.choice(device_ids)
            uid = _r4.choice(student_ids + ['unknown', 'unknown'])
            atype = _r4.choice(alarm_types)
            alevel = _r4.choice([1,1,2,2,2,3])
            atime = (now - timedelta(days=_r4.randint(0,14), hours=_r4.randint(0,23))).strftime('%Y-%m-%d %H:%M:%S')
            handled = 1 if _r4.random() > 0.4 else 0
            deal_stid = _r4.choice(st_ids) if handled else None
            deal_time = (now - timedelta(days=_r4.randint(0,7), hours=_r4.randint(0,23))).strftime('%Y-%m-%d %H:%M:%S') if handled else None
            remark = _r4.choice(remarks_pool) if _r4.random() > 0.3 else None
            alarms.append((did, uid, atype, atime, alevel, handled, deal_stid, deal_time, remark))
        cursor.executemany(
            "INSERT INTO alarm_record (d_id, u_id, a_type, a_time, a_level, a_handle, deal_stid, deal_time, a_remark) VALUES (?,?,?,?,?,?,?,?,?)",
            alarms
        )

    # 更新宿舍当前人数（根据实际学生数）
    cursor.execute("""
        UPDATE dormitory SET r_now = (
            SELECT COUNT(*) FROM student WHERE student.r_id = dormitory.r_id AND student.s_status = 1
        )
    """)

    # 更新楼栋负责宿管
    cursor.execute("UPDATE building SET st_id='ST001' WHERE b_id='B001'")
    cursor.execute("UPDATE building SET st_id='ST002' WHERE b_id='B002'")
    cursor.execute("UPDATE building SET st_id='ST003' WHERE b_id='B003'")
    cursor.execute("UPDATE building SET st_id='ST004' WHERE b_id='B004'")
    cursor.execute("UPDATE building SET st_id='ST006' WHERE b_id='B005'")
    cursor.execute("UPDATE building SET st_id='ST007' WHERE b_id='B006'")

    db.commit()


# ---------------------------------------------------------------------------
# 每次请求前初始化数据库（仅首次创建）
# ---------------------------------------------------------------------------
@app.before_request
def before_request():
    if not hasattr(app, '_db_initialized'):
        init_db()
        app._db_initialized = True


# ---------------------------------------------------------------------------
# 分页辅助
# ---------------------------------------------------------------------------
def paginate(query, page, per_page=15):
    """对数据库查询结果进行分页"""
    rows = list(query)
    total = len(rows)
    total_pages = max(1, (total + per_page - 1) // per_page)
    page = max(1, min(page, total_pages))
    start = (page - 1) * per_page
    return {
        'rows': rows[start:start + per_page],
        'page': page,
        'total_pages': total_pages,
        'total': total,
        'per_page': per_page,
    }


def get_page():
    return max(1, request.args.get('page', 1, type=int))


# ---------------------------------------------------------------------------
# ==================== 首页 Dashboard =======================================
# ---------------------------------------------------------------------------
@app.route('/')
def index():
    db = get_db()
    stats = {
        'student_count': db.execute("SELECT COUNT(*) FROM student WHERE s_status=1").fetchone()[0],
        'dormitory_total': db.execute("SELECT COUNT(*) FROM dormitory").fetchone()[0],
        'building_count': db.execute("SELECT COUNT(*) FROM building WHERE b_status=1").fetchone()[0],
        'device_online': db.execute("SELECT COUNT(*) FROM access_device WHERE d_status=1").fetchone()[0],
        'visitor_today': db.execute(
            "SELECT COUNT(*) FROM visitor WHERE date(v_intime)=date('now')"
        ).fetchone()[0],
        'access_today': db.execute(
            "SELECT COUNT(*) FROM access_record WHERE date(rec_time)=date('now')"
        ).fetchone()[0],
        'alarm_pending': db.execute(
            "SELECT COUNT(*) FROM alarm_record WHERE a_handle=0"
        ).fetchone()[0],
        'total_occupied': db.execute("SELECT SUM(r_now) FROM dormitory").fetchone()[0] or 0,
    }
    # 最近通行记录
    recent = db.execute(
        "SELECT * FROM access_record ORDER BY rec_time DESC LIMIT 10"
    ).fetchall()
    # 未处理报警
    alarms = db.execute(
        "SELECT * FROM alarm_record WHERE a_handle=0 ORDER BY a_time DESC LIMIT 5"
    ).fetchall()
    # 当前在访客人
    visitors = db.execute(
        "SELECT * FROM visitor WHERE v_status=1 ORDER BY v_intime DESC LIMIT 5"
    ).fetchall()

    return render_template('index.html', stats=stats, recent=recent, alarms=alarms, visitors=visitors)


# ---------------------------------------------------------------------------
# ==================== 学生信息  CRUD =======================================
# ---------------------------------------------------------------------------
@app.route('/student')
def student_list():
    db = get_db()
    search = request.args.get('search', '').strip()
    if search:
        rows = db.execute(
            """SELECT s.*, r.r_num, b.b_name
               FROM student s
               LEFT JOIN dormitory r ON s.r_id = r.r_id
               LEFT JOIN building b ON r.b_id = b.b_id
               WHERE s.s_name LIKE ? OR s.s_id LIKE ? OR s.s_college LIKE ?
               ORDER BY s.s_createtime DESC""",
            (f'%{search}%', f'%{search}%', f'%{search}%')
        ).fetchall()
    else:
        rows = db.execute(
            """SELECT s.*, r.r_num, b.b_name
               FROM student s
               LEFT JOIN dormitory r ON s.r_id = r.r_id
               LEFT JOIN building b ON r.b_id = b.b_id
               ORDER BY s.s_createtime DESC"""
        ).fetchall()
    pg = paginate(rows, get_page(), per_page=12)
    dormitories = db.execute("SELECT r_id, r_num FROM dormitory WHERE r_status=1").fetchall()
    return render_template('student_list.html', pg=pg, search=search, dormitories=dormitories)


@app.route('/student/add', methods=['GET', 'POST'])
def student_add():
    db = get_db()
    if request.method == 'POST':
        try:
            db.execute(
                """INSERT INTO student (s_id, s_name, s_sex, s_college, s_major, s_phone, s_idcard, r_id, s_status)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (request.form['s_id'], request.form['s_name'], request.form['s_sex'],
                 request.form['s_college'], request.form['s_major'], request.form['s_phone'],
                 request.form['s_idcard'] or None, request.form['r_id'],
                 request.form.get('s_status', 1, type=int))
            )
            # 更新宿舍当前人数
            db.execute("UPDATE dormitory SET r_now = (SELECT COUNT(*) FROM student WHERE r_id=? AND s_status=1) WHERE r_id=?",
                       (request.form['r_id'], request.form['r_id']))
            db.commit()
            flash('学生信息添加成功！', 'success')
            return redirect(url_for('student_list'))
        except sqlite3.IntegrityError as e:
            flash(f'添加失败：数据违反唯一约束 - {e}', 'danger')
    dormitories = db.execute("SELECT r_id, r_num FROM dormitory WHERE r_status=1").fetchall()
    return render_template('student_form.html', student=None, dormitories=dormitories, action='add')


@app.route('/student/edit/<s_id>', methods=['GET', 'POST'])
def student_edit(s_id):
    db = get_db()
    student = db.execute("SELECT * FROM student WHERE s_id=?", (s_id,)).fetchone()
    if not student:
        flash('学生不存在', 'danger')
        return redirect(url_for('student_list'))
    if request.method == 'POST':
        old_r_id = student['r_id']
        new_r_id = request.form['r_id']
        try:
            db.execute(
                """UPDATE student SET s_name=?, s_sex=?, s_college=?, s_major=?, s_phone=?,
                   s_idcard=?, r_id=?, s_status=? WHERE s_id=?""",
                (request.form['s_name'], request.form['s_sex'], request.form['s_college'],
                 request.form['s_major'], request.form['s_phone'],
                 request.form['s_idcard'] or None, new_r_id,
                 request.form.get('s_status', 1, type=int), s_id)
            )
            # 重新计算两间宿舍人数
            for rid in {old_r_id, new_r_id}:
                db.execute("UPDATE dormitory SET r_now = (SELECT COUNT(*) FROM student WHERE r_id=? AND s_status=1) WHERE r_id=?", (rid, rid))
            db.commit()
            flash('学生信息更新成功！', 'success')
            return redirect(url_for('student_list'))
        except sqlite3.IntegrityError as e:
            flash(f'更新失败：{e}', 'danger')
    dormitories = db.execute("SELECT r_id, r_num FROM dormitory WHERE r_status=1").fetchall()
    return render_template('student_form.html', student=student, dormitories=dormitories, action='edit')


@app.route('/student/delete/<s_id>', methods=['POST'])
def student_delete(s_id):
    db = get_db()
    student = db.execute("SELECT r_id FROM student WHERE s_id=?", (s_id,)).fetchone()
    if student:
        db.execute("DELETE FROM student WHERE s_id=?", (s_id,))
        db.execute("UPDATE dormitory SET r_now = (SELECT COUNT(*) FROM student WHERE r_id=? AND s_status=1) WHERE r_id=?",
                   (student['r_id'], student['r_id']))
        db.commit()
        flash('学生信息已删除', 'info')
    return redirect(url_for('student_list'))


# ---------------------------------------------------------------------------
# ==================== 宿舍房间 CRUD ========================================
# ---------------------------------------------------------------------------
@app.route('/dormitory')
def dormitory_list():
    db = get_db()
    search = request.args.get('search', '').strip()
    if search:
        rows = db.execute(
            """SELECT d.*, b.b_name
               FROM dormitory d
               LEFT JOIN building b ON d.b_id = b.b_id
               WHERE d.r_id LIKE ? OR d.r_num LIKE ? OR b.b_name LIKE ?
               ORDER BY d.b_id, d.r_floor, d.r_num""",
            (f'%{search}%', f'%{search}%', f'%{search}%')
        ).fetchall()
    else:
        rows = db.execute(
            """SELECT d.*, b.b_name
               FROM dormitory d
               LEFT JOIN building b ON d.b_id = b.b_id
               ORDER BY d.b_id, d.r_floor, d.r_num"""
        ).fetchall()
    pg = paginate(rows, get_page(), per_page=12)
    buildings = db.execute("SELECT b_id, b_name FROM building WHERE b_status=1").fetchall()
    return render_template('dormitory_list.html', pg=pg, search=search, buildings=buildings)


@app.route('/dormitory/add', methods=['GET', 'POST'])
def dormitory_add():
    db = get_db()
    if request.method == 'POST':
        try:
            db.execute(
                """INSERT INTO dormitory (r_id, b_id, r_num, r_type, r_max, r_now, r_floor, r_status)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (request.form['r_id'], request.form['b_id'], request.form['r_num'],
                 request.form['r_type'], request.form['r_max'], 0,
                 request.form['r_floor'], request.form.get('r_status', 1, type=int))
            )
            db.commit()
            flash('宿舍房间添加成功！', 'success')
            return redirect(url_for('dormitory_list'))
        except sqlite3.IntegrityError as e:
            flash(f'添加失败：{e}', 'danger')
    buildings = db.execute("SELECT b_id, b_name FROM building WHERE b_status=1").fetchall()
    return render_template('dormitory_form.html', room=None, buildings=buildings, action='add')


@app.route('/dormitory/edit/<r_id>', methods=['GET', 'POST'])
def dormitory_edit(r_id):
    db = get_db()
    room = db.execute("SELECT * FROM dormitory WHERE r_id=?", (r_id,)).fetchone()
    if not room:
        flash('房间不存在', 'danger')
        return redirect(url_for('dormitory_list'))
    if request.method == 'POST':
        try:
            db.execute(
                """UPDATE dormitory SET b_id=?, r_num=?, r_type=?, r_max=?,
                   r_floor=?, r_status=? WHERE r_id=?""",
                (request.form['b_id'], request.form['r_num'], request.form['r_type'],
                 request.form['r_max'], request.form['r_floor'],
                 request.form.get('r_status', 1, type=int), r_id)
            )
            db.commit()
            flash('宿舍房间更新成功！', 'success')
            return redirect(url_for('dormitory_list'))
        except sqlite3.IntegrityError as e:
            flash(f'更新失败：{e}', 'danger')
    buildings = db.execute("SELECT b_id, b_name FROM building").fetchall()
    return render_template('dormitory_form.html', room=room, buildings=buildings, action='edit')


@app.route('/dormitory/delete/<r_id>', methods=['POST'])
def dormitory_delete(r_id):
    db = get_db()
    db.execute("DELETE FROM dormitory WHERE r_id=?", (r_id,))
    db.commit()
    flash('宿舍房间已删除', 'info')
    return redirect(url_for('dormitory_list'))


# ---------------------------------------------------------------------------
# ==================== 楼栋信息 CRUD ========================================
# ---------------------------------------------------------------------------
@app.route('/building')
def building_list():
    db = get_db()
    rows = db.execute(
        """SELECT b.*, a.st_name
           FROM building b
           LEFT JOIN dormitory_admin a ON b.st_id = a.st_id
           ORDER BY b.b_id"""
    ).fetchall()
    pg = paginate(rows, get_page(), per_page=10)
    admins = db.execute("SELECT st_id, st_name FROM dormitory_admin WHERE st_status=1").fetchall()
    return render_template('building_list.html', pg=pg, admins=admins)


@app.route('/building/add', methods=['GET', 'POST'])
def building_add():
    db = get_db()
    if request.method == 'POST':
        try:
            db.execute(
                "INSERT INTO building (b_id, b_name, b_area, b_totalfloor, st_id, b_status) VALUES (?,?,?,?,?,?)",
                (request.form['b_id'], request.form['b_name'], request.form['b_area'],
                 request.form['b_totalfloor'], request.form.get('st_id') or None,
                 request.form.get('b_status', 1, type=int))
            )
            db.commit()
            flash('楼栋信息添加成功！', 'success')
            return redirect(url_for('building_list'))
        except sqlite3.IntegrityError as e:
            flash(f'添加失败：{e}', 'danger')
    admins = db.execute("SELECT st_id, st_name FROM dormitory_admin WHERE st_status=1").fetchall()
    return render_template('building_form.html', building=None, admins=admins, action='add')


@app.route('/building/edit/<b_id>', methods=['GET', 'POST'])
def building_edit(b_id):
    db = get_db()
    building = db.execute("SELECT * FROM building WHERE b_id=?", (b_id,)).fetchone()
    if not building:
        flash('楼栋不存在', 'danger')
        return redirect(url_for('building_list'))
    if request.method == 'POST':
        try:
            db.execute(
                "UPDATE building SET b_name=?, b_area=?, b_totalfloor=?, st_id=?, b_status=? WHERE b_id=?",
                (request.form['b_name'], request.form['b_area'], request.form['b_totalfloor'],
                 request.form.get('st_id') or None,
                 request.form.get('b_status', 1, type=int), b_id)
            )
            db.commit()
            flash('楼栋信息更新成功！', 'success')
            return redirect(url_for('building_list'))
        except sqlite3.IntegrityError as e:
            flash(f'更新失败：{e}', 'danger')
    admins = db.execute("SELECT st_id, st_name FROM dormitory_admin WHERE st_status=1").fetchall()
    return render_template('building_form.html', building=building, admins=admins, action='edit')


@app.route('/building/delete/<b_id>', methods=['POST'])
def building_delete(b_id):
    db = get_db()
    db.execute("DELETE FROM building WHERE b_id=?", (b_id,))
    db.commit()
    flash('楼栋信息已删除', 'info')
    return redirect(url_for('building_list'))


# ---------------------------------------------------------------------------
# ==================== 门禁设备 CRUD ========================================
# ---------------------------------------------------------------------------
@app.route('/device')
def device_list():
    db = get_db()
    search = request.args.get('search', '').strip()
    if search:
        rows = db.execute(
            """SELECT d.*, b.b_name
               FROM access_device d
               LEFT JOIN building b ON d.b_id = b.b_id
               WHERE d.d_name LIKE ? OR d.d_location LIKE ? OR b.b_name LIKE ?
               ORDER BY d.b_id, d.d_id""",
            (f'%{search}%', f'%{search}%', f'%{search}%')
        ).fetchall()
    else:
        rows = db.execute(
            """SELECT d.*, b.b_name
               FROM access_device d
               LEFT JOIN building b ON d.b_id = b.b_id
               ORDER BY d.b_id, d.d_id"""
        ).fetchall()
    pg = paginate(rows, get_page(), per_page=12)
    buildings = db.execute("SELECT b_id, b_name FROM building").fetchall()
    return render_template('device_list.html', pg=pg, search=search, buildings=buildings)


@app.route('/device/add', methods=['GET', 'POST'])
def device_add():
    db = get_db()
    if request.method == 'POST':
        try:
            db.execute(
                """INSERT INTO access_device (d_id, d_name, b_id, d_location, d_type, d_status)
                   VALUES (?,?,?,?,?,?)""",
                (request.form['d_id'], request.form['d_name'], request.form['b_id'],
                 request.form['d_location'], request.form['d_type'],
                 request.form.get('d_status', 1, type=int))
            )
            db.commit()
            flash('门禁设备添加成功！', 'success')
            return redirect(url_for('device_list'))
        except sqlite3.IntegrityError as e:
            flash(f'添加失败：{e}', 'danger')
    buildings = db.execute("SELECT b_id, b_name FROM building").fetchall()
    return render_template('device_form.html', device=None, buildings=buildings, action='add')


@app.route('/device/edit/<d_id>', methods=['GET', 'POST'])
def device_edit(d_id):
    db = get_db()
    device = db.execute("SELECT * FROM access_device WHERE d_id=?", (d_id,)).fetchone()
    if not device:
        flash('设备不存在', 'danger')
        return redirect(url_for('device_list'))
    if request.method == 'POST':
        try:
            db.execute(
                """UPDATE access_device SET d_name=?, b_id=?, d_location=?, d_type=?, d_status=?
                   WHERE d_id=?""",
                (request.form['d_name'], request.form['b_id'], request.form['d_location'],
                 request.form['d_type'], request.form.get('d_status', 1, type=int), d_id)
            )
            db.commit()
            flash('设备信息更新成功！', 'success')
            return redirect(url_for('device_list'))
        except sqlite3.IntegrityError as e:
            flash(f'更新失败：{e}', 'danger')
    buildings = db.execute("SELECT b_id, b_name FROM building").fetchall()
    return render_template('device_form.html', device=device, buildings=buildings, action='edit')


@app.route('/device/delete/<d_id>', methods=['POST'])
def device_delete(d_id):
    db = get_db()
    db.execute("DELETE FROM access_device WHERE d_id=?", (d_id,))
    db.commit()
    flash('设备已删除', 'info')
    return redirect(url_for('device_list'))


# ---------------------------------------------------------------------------
# ==================== 通行记录（只读 + 搜索，模拟刷卡）======================
# ---------------------------------------------------------------------------
@app.route('/access_record')
def access_record_list():
    db = get_db()
    search = request.args.get('search', '').strip()
    u_type_filter = request.args.get('u_type', '').strip()
    inout_filter = request.args.get('inout', '').strip()

    query = """SELECT ar.*, d.d_name
               FROM access_record ar
               LEFT JOIN access_device d ON ar.d_id = d.d_id
               WHERE 1=1"""
    params = []
    if search:
        query += " AND (ar.u_id LIKE ? OR d.d_name LIKE ?)"
        params.extend([f'%{search}%', f'%{search}%'])
    if u_type_filter:
        query += " AND ar.u_type = ?"
        params.append(u_type_filter)
    if inout_filter:
        query += " AND ar.rec_inout = ?"
        params.append(inout_filter)

    query += " ORDER BY ar.rec_time DESC"
    rows = db.execute(query, params).fetchall()
    pg = paginate(rows, get_page(), per_page=15)
    return render_template('access_record_list.html', pg=pg, search=search,
                           u_type_filter=u_type_filter, inout_filter=inout_filter)


@app.route('/access_record/add', methods=['GET', 'POST'])
def access_record_add():
    """模拟刷卡/通行"""
    db = get_db()
    if request.method == 'POST':
        try:
            db.execute(
                "INSERT INTO access_record (u_id, u_type, d_id, rec_inout, rec_state) VALUES (?,?,?,?,?)",
                (request.form['u_id'], request.form['u_type'], request.form['d_id'],
                 request.form['rec_inout'], request.form.get('rec_state', 1, type=int))
            )
            db.commit()
            flash('通行记录添加成功！', 'success')
            return redirect(url_for('access_record_list'))
        except sqlite3.IntegrityError as e:
            flash(f'添加失败：{e}', 'danger')
    devices = db.execute("SELECT d_id, d_name FROM access_device WHERE d_status=1").fetchall()
    return render_template('access_record_form.html', devices=devices)


# ---------------------------------------------------------------------------
# ==================== 访客信息 CRUD ========================================
# ---------------------------------------------------------------------------
@app.route('/visitor')
def visitor_list():
    db = get_db()
    search = request.args.get('search', '').strip()
    if search:
        rows = db.execute(
            """SELECT v.*, s.s_name
               FROM visitor v
               LEFT JOIN student s ON v.s_id = s.s_id
               WHERE v.v_name LIKE ? OR v.v_id LIKE ? OR s.s_name LIKE ?
               ORDER BY v.v_intime DESC""",
            (f'%{search}%', f'%{search}%', f'%{search}%')
        ).fetchall()
    else:
        rows = db.execute(
            """SELECT v.*, s.s_name
               FROM visitor v
               LEFT JOIN student s ON v.s_id = s.s_id
               ORDER BY v.v_intime DESC"""
        ).fetchall()
    pg = paginate(rows, get_page(), per_page=12)
    students = db.execute("SELECT s_id, s_name FROM student WHERE s_status=1").fetchall()
    return render_template('visitor_list.html', pg=pg, search=search, students=students)


@app.route('/visitor/add', methods=['GET', 'POST'])
def visitor_add():
    db = get_db()
    if request.method == 'POST':
        try:
            db.execute(
                """INSERT INTO visitor (v_id, s_id, v_name, v_phone, v_idcard, v_purpose, v_status)
                   VALUES (?,?,?,?,?,?,?)""",
                (request.form['v_id'], request.form['s_id'], request.form['v_name'],
                 request.form['v_phone'], request.form['v_idcard'] or None,
                 request.form['v_purpose'], request.form.get('v_status', 1, type=int))
            )
            db.commit()
            flash('访客信息添加成功！', 'success')
            return redirect(url_for('visitor_list'))
        except sqlite3.IntegrityError as e:
            flash(f'添加失败：{e}', 'danger')
    students = db.execute("SELECT s_id, s_name FROM student WHERE s_status=1").fetchall()
    return render_template('visitor_form.html', visitor=None, students=students, action='add')


@app.route('/visitor/edit/<v_id>', methods=['GET', 'POST'])
def visitor_edit(v_id):
    db = get_db()
    visitor = db.execute("SELECT * FROM visitor WHERE v_id=?", (v_id,)).fetchone()
    if not visitor:
        flash('访客不存在', 'danger')
        return redirect(url_for('visitor_list'))
    if request.method == 'POST':
        try:
            db.execute(
                """UPDATE visitor SET s_id=?, v_name=?, v_phone=?, v_idcard=?, v_purpose=?,
                   v_outtime=?, v_status=? WHERE v_id=?""",
                (request.form['s_id'], request.form['v_name'], request.form['v_phone'],
                 request.form['v_idcard'] or None, request.form['v_purpose'],
                 request.form.get('v_outtime') or None,
                 request.form.get('v_status', 1, type=int), v_id)
            )
            db.commit()
            flash('访客信息更新成功！', 'success')
            return redirect(url_for('visitor_list'))
        except sqlite3.IntegrityError as e:
            flash(f'更新失败：{e}', 'danger')
    students = db.execute("SELECT s_id, s_name FROM student WHERE s_status=1").fetchall()
    return render_template('visitor_form.html', visitor=visitor, students=students, action='edit')


@app.route('/visitor/delete/<v_id>', methods=['POST'])
def visitor_delete(v_id):
    db = get_db()
    db.execute("DELETE FROM visitor WHERE v_id=?", (v_id,))
    db.commit()
    flash('访客信息已删除', 'info')
    return redirect(url_for('visitor_list'))


@app.route('/visitor/checkout/<v_id>', methods=['POST'])
def visitor_checkout(v_id):
    """访客签退"""
    db = get_db()
    db.execute("UPDATE visitor SET v_outtime=datetime('now','localtime'), v_status=0 WHERE v_id=?", (v_id,))
    # 同时使关联的临时权限失效
    db.execute("UPDATE temp_permission SET p_status=0 WHERE u_id=? AND u_type='visitor' AND p_status=1", (v_id,))
    db.commit()
    flash('访客已签退，临时权限已失效', 'success')
    return redirect(url_for('visitor_list'))


# ---------------------------------------------------------------------------
# ==================== 临时权限 CRUD ========================================
# ---------------------------------------------------------------------------
@app.route('/temp_permission')
def temp_permission_list():
    db = get_db()
    rows = db.execute(
        """SELECT tp.*, d.d_name, a.st_name
           FROM temp_permission tp
           LEFT JOIN access_device d ON tp.d_id = d.d_id
           LEFT JOIN dormitory_admin a ON tp.st_id = a.st_id
           ORDER BY tp.p_createtime DESC"""
    ).fetchall()
    pg = paginate(rows, get_page(), per_page=12)
    devices = db.execute("SELECT d_id, d_name FROM access_device WHERE d_status=1").fetchall()
    admins = db.execute("SELECT st_id, st_name FROM dormitory_admin WHERE st_status=1").fetchall()
    return render_template('temp_permission_list.html', pg=pg, devices=devices, admins=admins)


@app.route('/temp_permission/add', methods=['GET', 'POST'])
def temp_permission_add():
    db = get_db()
    if request.method == 'POST':
        try:
            db.execute(
                """INSERT INTO temp_permission (p_id, u_id, u_type, d_id, p_starttime, p_endtime, st_id, p_status)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (request.form['p_id'], request.form['u_id'], request.form['u_type'],
                 request.form['d_id'], request.form['p_starttime'], request.form['p_endtime'],
                 request.form['st_id'], request.form.get('p_status', 1, type=int))
            )
            db.commit()
            flash('临时权限添加成功！', 'success')
            return redirect(url_for('temp_permission_list'))
        except sqlite3.IntegrityError as e:
            flash(f'添加失败：{e}', 'danger')
    devices = db.execute("SELECT d_id, d_name FROM access_device WHERE d_status=1").fetchall()
    admins = db.execute("SELECT st_id, st_name FROM dormitory_admin WHERE st_status=1").fetchall()
    return render_template('temp_permission_form.html', perm=None, devices=devices, admins=admins, action='add')


@app.route('/temp_permission/edit/<p_id>', methods=['GET', 'POST'])
def temp_permission_edit(p_id):
    db = get_db()
    perm = db.execute("SELECT * FROM temp_permission WHERE p_id=?", (p_id,)).fetchone()
    if not perm:
        flash('权限记录不存在', 'danger')
        return redirect(url_for('temp_permission_list'))
    if request.method == 'POST':
        try:
            db.execute(
                """UPDATE temp_permission SET u_id=?, u_type=?, d_id=?, p_starttime=?, p_endtime=?,
                   st_id=?, p_status=? WHERE p_id=?""",
                (request.form['u_id'], request.form['u_type'], request.form['d_id'],
                 request.form['p_starttime'], request.form['p_endtime'],
                 request.form['st_id'], request.form.get('p_status', 1, type=int), p_id)
            )
            db.commit()
            flash('临时权限更新成功！', 'success')
            return redirect(url_for('temp_permission_list'))
        except sqlite3.IntegrityError as e:
            flash(f'更新失败：{e}', 'danger')
    devices = db.execute("SELECT d_id, d_name FROM access_device WHERE d_status=1").fetchall()
    admins = db.execute("SELECT st_id, st_name FROM dormitory_admin WHERE st_status=1").fetchall()
    return render_template('temp_permission_form.html', perm=perm, devices=devices, admins=admins, action='edit')


@app.route('/temp_permission/delete/<p_id>', methods=['POST'])
def temp_permission_delete(p_id):
    db = get_db()
    db.execute("DELETE FROM temp_permission WHERE p_id=?", (p_id,))
    db.commit()
    flash('临时权限已删除', 'info')
    return redirect(url_for('temp_permission_list'))


# ---------------------------------------------------------------------------
# ==================== 宿管信息 CRUD ========================================
# ---------------------------------------------------------------------------
@app.route('/admin')
def admin_list():
    db = get_db()
    rows = db.execute("SELECT * FROM dormitory_admin ORDER BY st_createtime DESC").fetchall()
    pg = paginate(rows, get_page(), per_page=12)
    return render_template('admin_list.html', pg=pg)


@app.route('/admin/add', methods=['GET', 'POST'])
def admin_add():
    db = get_db()
    if request.method == 'POST':
        try:
            db.execute(
                """INSERT INTO dormitory_admin (st_id, st_name, st_sex, st_phone, st_idcard, st_account, st_pwd, st_status)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (request.form['st_id'], request.form['st_name'], request.form['st_sex'],
                 request.form['st_phone'], request.form['st_idcard'] or None,
                 request.form['st_account'], request.form['st_pwd'],
                 request.form.get('st_status', 1, type=int))
            )
            db.commit()
            flash('宿管信息添加成功！', 'success')
            return redirect(url_for('admin_list'))
        except sqlite3.IntegrityError as e:
            flash(f'添加失败：{e}', 'danger')
    return render_template('admin_form.html', admin=None, action='add')


@app.route('/admin/edit/<st_id>', methods=['GET', 'POST'])
def admin_edit(st_id):
    db = get_db()
    admin = db.execute("SELECT * FROM dormitory_admin WHERE st_id=?", (st_id,)).fetchone()
    if not admin:
        flash('宿管不存在', 'danger')
        return redirect(url_for('admin_list'))
    if request.method == 'POST':
        try:
            db.execute(
                """UPDATE dormitory_admin SET st_name=?, st_sex=?, st_phone=?, st_idcard=?,
                   st_account=?, st_pwd=?, st_status=? WHERE st_id=?""",
                (request.form['st_name'], request.form['st_sex'], request.form['st_phone'],
                 request.form['st_idcard'] or None, request.form['st_account'],
                 request.form['st_pwd'], request.form.get('st_status', 1, type=int), st_id)
            )
            db.commit()
            flash('宿管信息更新成功！', 'success')
            return redirect(url_for('admin_list'))
        except sqlite3.IntegrityError as e:
            flash(f'更新失败：{e}', 'danger')
    return render_template('admin_form.html', admin=admin, action='edit')


@app.route('/admin/delete/<st_id>', methods=['POST'])
def admin_delete(st_id):
    db = get_db()
    db.execute("DELETE FROM dormitory_admin WHERE st_id=?", (st_id,))
    db.commit()
    flash('宿管信息已删除', 'info')
    return redirect(url_for('admin_list'))


# ---------------------------------------------------------------------------
# ==================== 报警记录 CRUD ========================================
# ---------------------------------------------------------------------------
@app.route('/alarm')
def alarm_list():
    db = get_db()
    search = request.args.get('search', '').strip()
    level_filter = request.args.get('level', '').strip()
    handle_filter = request.args.get('handle', '').strip()

    query = """SELECT ar.*, d.d_name, a.st_name as handler_name
               FROM alarm_record ar
               LEFT JOIN access_device d ON ar.d_id = d.d_id
               LEFT JOIN dormitory_admin a ON ar.deal_stid = a.st_id
               WHERE 1=1"""
    params = []
    if search:
        query += " AND (ar.a_type LIKE ? OR ar.u_id LIKE ?)"
        params.extend([f'%{search}%', f'%{search}%'])
    if level_filter:
        query += " AND ar.a_level = ?"
        params.append(level_filter)
    if handle_filter != '':
        query += " AND ar.a_handle = ?"
        params.append(int(handle_filter))

    query += " ORDER BY ar.a_time DESC"
    rows = db.execute(query, params).fetchall()
    pg = paginate(rows, get_page(), per_page=12)
    admins = db.execute("SELECT st_id, st_name FROM dormitory_admin WHERE st_status=1").fetchall()
    return render_template('alarm_list.html', pg=pg, search=search,
                           level_filter=level_filter, handle_filter=handle_filter, admins=admins)


@app.route('/alarm/add', methods=['GET', 'POST'])
def alarm_add():
    db = get_db()
    if request.method == 'POST':
        try:
            db.execute(
                """INSERT INTO alarm_record (d_id, u_id, a_type, a_level, a_remark)
                   VALUES (?,?,?,?,?)""",
                (request.form['d_id'], request.form['u_id'], request.form['a_type'],
                 request.form['a_level'], request.form.get('a_remark', ''))
            )
            db.commit()
            flash('报警记录添加成功！', 'success')
            return redirect(url_for('alarm_list'))
        except sqlite3.IntegrityError as e:
            flash(f'添加失败：{e}', 'danger')
    devices = db.execute("SELECT d_id, d_name FROM access_device").fetchall()
    return render_template('alarm_form.html', alarm=None, devices=devices, action='add')


@app.route('/alarm/edit/<int:a_id>', methods=['GET', 'POST'])
def alarm_edit(a_id):
    db = get_db()
    alarm = db.execute("SELECT * FROM alarm_record WHERE a_id=?", (a_id,)).fetchone()
    if not alarm:
        flash('报警记录不存在', 'danger')
        return redirect(url_for('alarm_list'))
    if request.method == 'POST':
        try:
            db.execute(
                """UPDATE alarm_record SET d_id=?, u_id=?, a_type=?, a_level=?, a_remark=?
                   WHERE a_id=?""",
                (request.form['d_id'], request.form['u_id'], request.form['a_type'],
                 request.form['a_level'], request.form.get('a_remark', ''), a_id)
            )
            db.commit()
            flash('报警记录更新成功！', 'success')
            return redirect(url_for('alarm_list'))
        except sqlite3.IntegrityError as e:
            flash(f'更新失败：{e}', 'danger')
    devices = db.execute("SELECT d_id, d_name FROM access_device").fetchall()
    return render_template('alarm_form.html', alarm=alarm, devices=devices, action='edit')


@app.route('/alarm/handle/<int:a_id>', methods=['POST'])
def alarm_handle(a_id):
    """处理报警"""
    db = get_db()
    db.execute(
        """UPDATE alarm_record SET a_handle=1, deal_stid=?, deal_time=datetime('now','localtime')
           WHERE a_id=?""",
        (request.form['deal_stid'], a_id)
    )
    db.commit()
    flash('报警已处理', 'success')
    return redirect(url_for('alarm_list'))


@app.route('/alarm/delete/<int:a_id>', methods=['POST'])
def alarm_delete(a_id):
    db = get_db()
    db.execute("DELETE FROM alarm_record WHERE a_id=?", (a_id,))
    db.commit()
    flash('报警记录已删除', 'info')
    return redirect(url_for('alarm_list'))


# ---------------------------------------------------------------------------
# ==================== 统计分析路由 =========================================
# ---------------------------------------------------------------------------
@app.route('/stats')
def stats():
    db = get_db()
    # 各楼栋入住率
    building_occ = db.execute(
        """SELECT b.b_name, SUM(d.r_max) as total_cap, SUM(d.r_now) as occupied,
           ROUND(CAST(SUM(d.r_now) AS FLOAT)/SUM(d.r_max)*100, 1) as rate
           FROM building b
           JOIN dormitory d ON b.b_id = d.b_id
           GROUP BY b.b_id ORDER BY rate DESC"""
    ).fetchall()

    # 各设备通行量（近7天）
    device_traffic = db.execute(
        """SELECT d.d_name, COUNT(*) as cnt
           FROM access_record ar
           JOIN access_device d ON ar.d_id = d.d_id
           WHERE ar.rec_time >= datetime('now','-7 days')
           GROUP BY ar.d_id ORDER BY cnt DESC"""
    ).fetchall()

    # 每日通行量趋势（近14天）
    daily_trend = db.execute(
        """SELECT date(rec_time) as day, COUNT(*) as cnt,
           SUM(CASE WHEN rec_inout='进' THEN 1 ELSE 0 END) as in_count,
           SUM(CASE WHEN rec_inout='出' THEN 1 ELSE 0 END) as out_count
           FROM access_record
           WHERE rec_time >= datetime('now','-14 days')
           GROUP BY date(rec_time) ORDER BY day"""
    ).fetchall()

    # 报警分类统计
    alarm_stats = db.execute(
        """SELECT a_type, a_level, COUNT(*) as cnt
           FROM alarm_record GROUP BY a_type, a_level ORDER BY cnt DESC"""
    ).fetchall()

    # 访客统计
    visitor_stats = db.execute(
        """SELECT date(v_intime) as day, COUNT(*) as total,
           SUM(CASE WHEN v_status=1 THEN 1 ELSE 0 END) as active
           FROM visitor
           WHERE v_intime >= datetime('now','-14 days')
           GROUP BY date(v_intime) ORDER BY day"""
    ).fetchall()

    return render_template('stats.html', building_occ=building_occ,
                           device_traffic=device_traffic, daily_trend=daily_trend,
                           alarm_stats=alarm_stats, visitor_stats=visitor_stats)


# ---------------------------------------------------------------------------
# ==================== 启动入口 =============================================
# ---------------------------------------------------------------------------
if __name__ == '__main__':
    import os as _os
    port = int(_os.environ.get('PORT', 5000))
    print("=" * 60)
    print("  宿舍门禁管理系统 - Dormitory Access Control System")
    print(f"  访问地址: http://127.0.0.1:{port}")
    print("=" * 60)
    app.run(debug=False, host='0.0.0.0', port=port)
