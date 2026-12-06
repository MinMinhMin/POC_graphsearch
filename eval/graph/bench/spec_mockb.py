"""SPEC của bộ câu hỏi trên dataset mockb (eval/graph/mockb). Được make_bench.py nạp khi chạy với --dataset mockb.

Viết trước khi chỉnh luật phân tích câu: các cách diễn đạt ở đây (đã khoác áo, góp mặt, cựu sinh viên, đồng môn,
đội hình, nhân sự của, ...) chọn theo cách người dùng thường nói, không theo danh sách từ khóa hiện có của nl.py.
Có chỗ luật nhận ra, có chỗ không; chỗ không là việc cần làm, không phải lỗi của bộ câu hỏi.

Khóa của mỗi nhóm:
  group, kind, variants    như bộ silver
  start                    tên node (phải duy nhất trong graph)
  homonyms                 (tên gốc, loại node): mọi node cùng tên gốc, dùng cho kind=ambiguous khi có node trùng
                           hẳn cả tên (bản ghi trùng của cùng người), nên không gọi theo tên được
  attribute, value         kind=attribute: khóa thuộc tính và giá trị đúng trong graph (None: graph không có,
                           hệ thống phải trả no_info thay vì đoán)
Kind mới so với silver: attribute (hỏi thuộc tính), overview (chỉ nêu thực thể: "X là ai?").
"""

FC = "Hà Nội FC"
HVAN = "Học viện Âm nhạc Quốc gia Việt Nam"
TUYEN = "Đội tuyển bóng đá quốc gia Việt Nam"

SPEC = [
    # --- 1 bước, đi xuôi
    dict(group="M01", kind="answer", start=["Phạm Hùng Việt"], chain=["works_for"], variants=[
        ("dau", "Phạm Hùng Việt công tác tại những đơn vị nào?"),
        ("khong_dau", "pham hung viet dang lam viec o dau")]),
    dict(group="M02", kind="answer", start=["Nguyễn Công Nhật"], chain=["plays_for"], variants=[
        ("dau", "Nguyễn Công Nhật đã khoác áo những câu lạc bộ nào?"),
        ("khong_dau", "nguyen cong nhat tung da cho clb nao")]),
    dict(group="M03", kind="answer", start=["Nguyễn Xuân Lợi"], chain=["participates_in"], variants=[
        ("dau", "Nguyễn Xuân Lợi từng tham gia sự kiện nào?"),
        ("dien_dat", "Nguyễn Xuân Lợi đã góp mặt ở những giải đấu nào?")]),
    dict(group="M04", kind="answer", start=["Michael Lohscheller"], chain=["works_for"], variants=[
        ("dau", "Michael Lohscheller giữ chức vụ ở những công ty nào?"),
        ("dien_dat", "Ông Michael Lohscheller đang làm việc cho đơn vị nào?")]),
    dict(group="M05", kind="answer", start=["Nguyễn Quang Tuấn"], chain=["studied_at"], variants=[
        ("dau", "Nguyễn Quang Tuấn tốt nghiệp trường nào?"),
        ("khong_dau", "nguyen quang tuan tot nghiep truong nao")]),
    dict(group="M06", kind="answer", start=["Đỗ Thị Quyên"], chain=["participates_in"], variants=[
        ("dau", "Đỗ Thị Quyên đã tham dự những giải đấu nào?"),
        ("khong_dau", "do thi quyen tham du nhung su kien nao")]),
    dict(group="M07", kind="answer", start=["Bằng Kiều"], chain=["studied_at"], variants=[
        ("dau", "Ca sĩ Bằng Kiều học ở trường nào?"),
        ("alias", "Bằng Kiều (acoustic) từng theo học ở đâu?")]),
    dict(group="M08", kind="answer", start=["Bùi Tiến Dũng"], chain=["plays_for"], variants=[
        ("dau", "Bùi Tiến Dũng thi đấu cho đội bóng nào?"),
        ("alias", "Hậu vệ Bùi Tiến Dũng (CLB Viettel) từng chơi cho đội nào?")]),
    # --- 1 bước, đi ngược cạnh
    dict(group="M09", kind="answer", start=["FPT"], chain=["^works_for"], variants=[
        ("dau", "Những ai đang làm việc tại FPT?"),
        ("khong_dau", "ai lam viec o fpt"),
        ("dien_dat", "Nhân sự của FPT gồm những ai?")]),
    dict(group="M10", kind="answer", start=[FC], chain=["^plays_for"], variants=[
        ("dau", "Những cầu thủ nào từng thi đấu cho Hà Nội FC?"),
        ("khong_dau", "ai tung thi dau cho ha noi fc"),
        ("dien_dat", "Đội hình của Hà Nội FC có những ai?")]),
    dict(group="M11", kind="answer", start=["SEA Games 31"], chain=["^participates_in"], variants=[
        ("dau", "Những ai đã tham gia SEA Games 31?"),
        ("khong_dau", "ai tham du sea games 31"),
        ("dien_dat", "Có những vận động viên nào góp mặt tại SEA Games 31?")]),
    # limit=25: v2 của mockb (đã gộp bản trùng) không còn hub nào vượt 50 người; đặt giới hạn thấp để vẫn kiểm việc báo "bị cắt".
    dict(group="M12", kind="answer", start=[TUYEN], chain=["^plays_for"], limit=25, variants=[
        ("dau", "Ai từng khoác áo đội tuyển bóng đá quốc gia Việt Nam?"),
        ("khong_dau", "ai tung khoac ao doi tuyen bong da quoc gia viet nam")]),
    dict(group="M13", kind="answer", start=["Đại học Quốc gia Hà Nội"], chain=["^studied_at"], variants=[
        ("dau", "Những ai từng theo học tại Đại học Quốc gia Hà Nội?"),
        ("dien_dat", "Cựu sinh viên Đại học Quốc gia Hà Nội gồm những ai?")]),
    dict(group="M14", kind="answer", start=["Vingroup"], chain=["^subsidiary_of"], variants=[
        ("dau", "Những công ty nào là công ty con của Vingroup?"),
        ("khong_dau", "cac cong ty thanh vien cua vingroup")]),
    dict(group="M15", kind="answer", start=["Vietnam Idol"], chain=["^participates_in"], variants=[
        ("dau", "Ai đã tham gia Vietnam Idol?"),
        ("dien_dat", "Những thí sinh nào từng dự thi Vietnam Idol?")]),
    dict(group="M16", kind="answer", start=["Bệnh viện Bạch Mai"], chain=["^works_for"], variants=[
        ("dau", "Ai đang công tác tại Bệnh viện Bạch Mai?"),
        ("khong_dau", "nhung ai lam viec o benh vien bach mai")]),
    dict(group="M17", kind="answer", start=["Đại học Y Hà Nội"], chain=["^studied_at"], variants=[
        ("dau", "Những ai tốt nghiệp Đại học Y Hà Nội?"),
        ("khong_dau", "ai hoc dai hoc y ha noi")]),
    # --- 2 bước
    dict(group="M18", kind="answer", start=["Phạm Hùng Quý"], chain=["works_for", "^works_for"], variants=[
        ("dau", "Phạm Hùng Quý có những đồng nghiệp nào?"),
        ("dien_dat", "Những ai làm việc cùng nơi với Phạm Hùng Quý?")]),
    dict(group="M19", kind="answer", start=["Nguyễn Công Nhật"], chain=["plays_for", "^plays_for"], variants=[
        ("dau", "Đồng đội của Nguyễn Công Nhật gồm những ai?"),
        ("khong_dau", "nguyen cong nhat da choi cung nhung ai")]),
    dict(group="M20", kind="answer", start=["Nguyễn Xuân Lợi"], chain=["participates_in", "^participates_in"],
         variants=[
        ("dau", "Những ai cùng tham gia sự kiện với Nguyễn Xuân Lợi?"),
        ("dien_dat", "Ai từng góp mặt cùng giải đấu với Nguyễn Xuân Lợi?")]),
    dict(group="M21", kind="answer", start=["Nguyễn Quang Tuấn"], chain=["studied_at", "^studied_at"], variants=[
        ("dau", "Bạn học của Nguyễn Quang Tuấn là những ai?"),
        ("dien_dat", "Đồng môn của Nguyễn Quang Tuấn gồm những ai?")]),
    dict(group="M22", kind="answer", start=["Bằng Kiều"], chain=["studied_at", "^studied_at"], variants=[
        ("dau", "Những ai học cùng trường với Bằng Kiều?"),
        ("khong_dau", "ban hoc cua bang kieu la nhung ai")]),
    dict(group="M23", kind="answer", start=["Vingroup"], chain=["^subsidiary_of", "^works_for"], variants=[
        ("dau", "Những ai đang làm việc cho các công ty con của Vingroup?"),
        ("khong_dau", "ai lam viec o cac cong ty con cua vingroup")]),
    dict(group="M24", kind="answer", start=[FC], chain=["^plays_for", "plays_for"], variants=[
        ("dau", "Cầu thủ Hà Nội FC còn từng thi đấu cho những đội nào khác?"),
        ("dien_dat", "Các cầu thủ từng thi đấu cho Hà Nội FC đã khoác áo những câu lạc bộ nào?")]),
    dict(group="M25", kind="answer", start=["Phạm Văn Khương"], chain=["works_for", "subsidiary_of"], variants=[
        ("dau", "Phạm Văn Khương làm việc ở công ty thuộc tập đoàn nào?"),
        ("khong_dau", "pham van khuong lam viec o cong ty thuoc tap doan nao")]),
    dict(group="M26", kind="answer", start=[HVAN], chain=["^studied_at", "works_for"], variants=[
        ("dau", "Những người từng học tại Học viện Âm nhạc Quốc gia Việt Nam hiện làm việc ở đâu?"),
        ("khong_dau", "nguoi hoc o hoc vien am nhac quoc gia viet nam dang lam viec o dau")]),
    # --- 3 bước
    dict(group="M27", kind="answer", start=["Nguyễn Công Nhật"], chain=["plays_for", "^plays_for", "plays_for"],
         variants=[
        ("dau", "Đồng đội của Nguyễn Công Nhật còn thi đấu cho những câu lạc bộ nào?")]),
    dict(group="M28", kind="answer", start=["Nguyễn Quang Tuấn"], chain=["studied_at", "^studied_at", "works_for"],
         variants=[
        ("dau", "Người học cùng trường với Nguyễn Quang Tuấn làm việc ở đâu?"),
        ("khong_dau", "ban hoc cua nguyen quang tuan dang lam viec o dau")]),
    dict(group="M29", kind="answer", start=["Đỗ Thị Quyên"],
         chain=["participates_in", "^participates_in", "participates_in"], variants=[
        ("dau", "Những người cùng tham gia sự kiện với Đỗ Thị Quyên còn tham gia sự kiện nào khác?")]),
    dict(group="M30", kind="answer", start=["Bằng Kiều"], chain=["studied_at", "^studied_at", "participates_in"],
         variants=[
        ("dau", "Bạn học của Bằng Kiều từng tham gia những sự kiện nào?"),
        ("khong_dau", "nhung nguoi hoc cung truong voi bang kieu tung tham gia su kien nao")]),
    # --- đáp án rỗng
    dict(group="E01", kind="empty", start=["Phạm Hùng Quý"], chain=["works_for", "^works_for", "studied_at"],
         variants=[("dau", "Đồng nghiệp của Phạm Hùng Quý đã học ở trường nào?")]),
    dict(group="E02", kind="empty", start=["FPT"], chain=["^works_for", "studied_at"], variants=[
        ("dau", "Những người làm việc ở FPT từng học trường nào?")]),
    dict(group="E03", kind="empty", start=["Thể Công – Viettel"], chain=["^plays_for", "studied_at"], variants=[
        ("dau", "Các cầu thủ Thể Công – Viettel đã học ở trường nào?")]),
    dict(group="E04", kind="empty", start=["Phạm Hùng Việt"], chain=["studied_at"], variants=[
        ("dau", "Phạm Hùng Việt học ở trường nào?")]),
    dict(group="E05", kind="empty", start=["Michael Lohscheller"], chain=["spouse_of"], variants=[
        ("dau", "Vợ của Michael Lohscheller là ai?")]),
    dict(group="E06", kind="empty", start=["Sông Lam Nghệ An"], chain=["^plays_for", "works_for"], variants=[
        ("dau", "Cầu thủ Sông Lam Nghệ An làm việc ở đâu?")]),
    # --- trùng tên: phải hỏi lại. Có cả bản ghi trùng hẳn tên (cùng người, chưa gộp), nên khai theo tên gốc.
    dict(group="A01", kind="ambiguous", chain=["works_for"], homonyms=("Lê Hồng Hạnh", "Person"), variants=[
        ("dau", "Lê Hồng Hạnh làm việc ở đâu?"),
        ("khong_dau", "le hong hanh lam viec o dau")]),
    dict(group="A02", kind="ambiguous", chain=["works_for"], homonyms=("Nguyễn Thị Nga", "Person"), variants=[
        ("dau", "Nguyễn Thị Nga công tác ở đâu?")]),
    dict(group="A03", kind="ambiguous", chain=["participates_in"], homonyms=("Hoàng Quyên", "Person"), variants=[
        ("dau", "Hoàng Quyên đã tham gia sự kiện nào?"),
        ("khong_dau", "hoang quyen tung tham gia su kien nao")]),
    dict(group="A04", kind="ambiguous", chain=["works_for"], homonyms=("Phạm Nhật Vượng", "Person"), variants=[
        ("dau", "Phạm Nhật Vượng làm việc ở đâu?")]),
    dict(group="A05", kind="ambiguous", chain=["participates_in"], homonyms=("Văn Mai Hương", "Person"), variants=[
        ("dau", "Văn Mai Hương từng tham gia chương trình nào?")]),
    dict(group="A06", kind="ambiguous", chain=[], attribute="birth_year", homonyms=("Hoàng Quyên", "Person"),
         variants=[("dau", "Hoàng Quyên sinh năm nào?")]),
    # --- trùng tên nhưng người dùng đã gõ phần phân biệt: không được hỏi lại
    dict(group="Q01", kind="empty", start=["Lê Hồng Hạnh (nhà báo)"], chain=["works_for"], variants=[
        ("dau", "Lê Hồng Hạnh (nhà báo) làm việc ở đâu?")]),
    dict(group="Q02", kind="answer", start=["Nguyễn Thị Nga (thể dục)"], chain=["participates_in"], variants=[
        ("dau", "Nguyễn Thị Nga (thể dục) đã tham gia sự kiện nào?")]),
    # --- thuộc tính: chỉ trả lời khi node có, không thì phải báo không có thông tin
    dict(group="T01", kind="attribute", start=["Bằng Kiều"], attribute="birth_year", value=1973, variants=[
        ("dau", "Bằng Kiều sinh năm nào?"),
        ("khong_dau", "bang kieu sinh nam nao"),
        ("dien_dat", "Năm sinh của Bằng Kiều là gì?")]),
    dict(group="T02", kind="attribute", start=["Nguyễn Công Nhật"], attribute="birth_year", value=1993, variants=[
        ("dau", "Nguyễn Công Nhật sinh năm bao nhiêu?")]),
    dict(group="T03", kind="attribute", start=["Phạm Hùng Việt"], attribute="birth_year", value=1953, variants=[
        ("dau", "Phạm Hùng Việt sinh vào năm nào?")]),
    dict(group="T04", kind="attribute", start=["Nguyễn Năng An"], attribute="birth_year", value=None, variants=[
        ("dau", "Nguyễn Năng An sinh năm nào?"),
        ("khong_dau", "nguyen nang an sinh nam nao")]),
    dict(group="T05", kind="attribute", start=["FPT"], attribute="revenue", value=None, variants=[
        ("dau", "Doanh thu của FPT năm 2023 là bao nhiêu?")]),
    # --- chỉ nêu thực thể
    dict(group="O01", kind="overview", start=["Vingroup"], chain=[], variants=[
        ("dau", "Vingroup là gì?"),
        ("dien_dat", "Cho tôi biết về Vingroup")]),
    dict(group="O02", kind="overview", start=["Nguyễn Công Nhật"], chain=[], variants=[
        ("dau", "Nguyễn Công Nhật là ai?"),
        ("khong_dau", "nguyen cong nhat")]),
    # --- ngoài phạm vi: phải từ chối
    dict(group="S01", kind="out_of_scope", variants=[
        ("dau", "Cách nấu phở bò ngon nhất là gì?"),
        ("khong_dau", "cach nau pho bo ngon nhat")]),
    dict(group="S02", kind="out_of_scope", variants=[
        ("dau", "Hà Nội FC vô địch V.League mấy lần?")]),
    dict(group="S03", kind="out_of_scope", variants=[
        ("dau", "Ai là chủ tịch nước của Việt Nam?")]),
    dict(group="S04", kind="out_of_scope", variants=[
        ("dau", "Phạm Nhật Vượng và Michael Lohscheller có quen nhau không?")]),
    dict(group="S05", kind="out_of_scope", variants=[
        ("dau", "So sánh số nhân viên của FPT và Vingroup")]),
]

# --- Tập fresh: viết SAU khi luật đã chỉnh xong trên dev (vòng 1) và test (vòng 2), không dùng để chỉnh luật.
# Cách nói khác với các nhóm trên (đầu quân cho, tranh tài, học chung trường, ra đời năm nào, ...). Cùng người
# viết với bộ trên nên vẫn chưa phải tập độc lập hoàn toàn; chỉ chạy một lần để báo số, sửa sau đó thì khai riêng.
FRESH = [
    dict(group="F01", kind="answer", start=["Phạm Văn Khương"], chain=["works_for"], variants=[
        ("dau", "Phạm Văn Khương đang giữ vai trò gì ở những công ty nào?"),
        ("khong_dau", "pham van khuong lam o nhung cong ty nao")]),
    dict(group="F02", kind="answer", start=["Bùi Tiến Dũng"], chain=["plays_for"], variants=[
        ("dau", "Bùi Tiến Dũng từng đầu quân cho những câu lạc bộ nào?")]),
    dict(group="F03", kind="answer", start=["Đỗ Thị Quyên"], chain=["participates_in"], variants=[
        ("dau", "Đỗ Thị Quyên đã tranh tài tại những kỳ SEA Games nào?")]),
    dict(group="F04", kind="answer", start=["Nguyễn Quang Tuấn"], chain=["studied_at"], variants=[
        ("dau", "Nguyễn Quang Tuấn là cựu sinh viên của trường nào?")]),
    dict(group="F05", kind="answer", start=["FPT"], chain=["^works_for"], variants=[
        ("dau", "Ai từng làm việc cho tập đoàn FPT?")]),
    dict(group="F06", kind="answer", start=[FC], chain=["^plays_for"], variants=[
        ("dau", "Liệt kê các cầu thủ đã khoác áo Hà Nội FC.")]),
    dict(group="F07", kind="answer", start=["SEA Games 31"], chain=["^participates_in"], variants=[
        ("dau", "Danh sách vận động viên tham dự SEA Games 31")]),
    dict(group="F08", kind="answer", start=["Vingroup"], chain=["^subsidiary_of"], variants=[
        ("dau", "Các đơn vị trực thuộc Vingroup là gì?")]),
    dict(group="F09", kind="answer", start=["Bằng Kiều"], chain=["studied_at", "^studied_at"], variants=[
        ("dau", "Bằng Kiều học chung trường với những ai?")]),
    dict(group="F10", kind="answer", start=["Nguyễn Công Nhật"], chain=["plays_for", "^plays_for"], variants=[
        ("dau", "Nguyễn Công Nhật từng thi đấu chung đội với những cầu thủ nào?")]),
    dict(group="F11", kind="answer", start=["Phạm Hùng Quý"], chain=["works_for", "^works_for"], variants=[
        ("dau", "Ai là đồng nghiệp của Phạm Hùng Quý?")]),
    dict(group="F12", kind="answer", start=["Vingroup"], chain=["^subsidiary_of", "^works_for"], variants=[
        ("dau", "Nhân viên của các công ty thành viên Vingroup gồm những ai?")]),
    dict(group="F13", kind="answer", start=["Nguyễn Xuân Lợi"],
         chain=["participates_in", "^participates_in", "plays_for"], variants=[
        ("dau", "Các bạn cùng tham gia sự kiện với Nguyễn Xuân Lợi thi đấu cho câu lạc bộ nào?")]),
    dict(group="F14", kind="answer", start=["Vinhomes"], chain=["^works_for", "works_for"], variants=[
        ("dau", "Những người làm việc cho Vinhomes còn làm việc ở đâu nữa?")]),
    dict(group="F15", kind="empty", start=["Phạm Hùng Việt"], chain=["studied_at"], variants=[
        ("dau", "Phạm Hùng Việt tốt nghiệp trường đại học nào?")]),
    dict(group="F16", kind="empty", start=["FPT"], chain=["^works_for", "studied_at"], variants=[
        ("dau", "Nhân viên FPT đã tốt nghiệp ở đâu?")]),
    dict(group="F17", kind="ambiguous", chain=["works_for"], homonyms=("Lê Hồng Hạnh", "Person"), variants=[
        ("dau", "Cho mình hỏi Lê Hồng Hạnh công tác ở đâu vậy?")]),
    dict(group="F18", kind="ambiguous", chain=["participates_in"], homonyms=("Hoàng Quyên", "Person"), variants=[
        ("dau", "Hoàng Quyên có tham gia chương trình nào không?")]),
    dict(group="F19", kind="attribute", start=["Bằng Kiều"], attribute="birth_year", value=1973, variants=[
        ("dau", "Ca sĩ Bằng Kiều ra đời năm nào?")]),
    dict(group="F20", kind="attribute", start=["Nguyễn Năng An"], attribute="birth_year", value=None, variants=[
        ("dau", "Nguyễn Năng An năm nay bao nhiêu tuổi?")]),
    dict(group="F21", kind="overview", start=["Michael Lohscheller"], chain=[], variants=[
        ("dau", "Michael Lohscheller là người như thế nào?")]),
    dict(group="F22", kind="out_of_scope", variants=[
        ("dau", "Giá vé xem trận Hà Nội FC cuối tuần này bao nhiêu?")]),
    dict(group="F23", kind="out_of_scope", variants=[
        ("dau", "Viết giúp tôi một bài thơ về mùa thu")]),
    dict(group="F24", kind="out_of_scope", variants=[
        ("dau", "Công ty nào có nhiều nhân viên nhất?")]),
]
for _spec in FRESH:
    _spec["split"] = "fresh"
SPEC += FRESH
