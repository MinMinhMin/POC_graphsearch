# Tập fresh vòng 3 (`fresh_questions.yaml`, 76 câu), dataset realb, gpt-4o-mini

Mỗi ô: trung bình số câu đạt qua các lần chạy [thấp nhất–cao nhất], (số lần chạy). Lật: số câu đạt ở lần này mà trượt ở lần khác (dao động giữa các lần chạy, code không đổi).

| Chế độ | fixed | semantic | vir2 | graph_vir2 |
|---|---|---|---|---|
| rules | 61.0 [61–61] (1) | 61.0 [61–61] (1) | 61.0 [61–61] (1) | 61.0 [61–61] (1) |
| auto | 63.0 [63–63] (1) | 65.0 [65–65] (1) | 67.0 [67–67] (1) | 66.0 [66–66] (1) |
| llm | 48.0 [46–49] (3), lật 7 | 58.7 [58–59] (3), lật 7 | 58.0 [57–59] (3), lật 4 | 57.3 [57–58] (3), lật 5 |
| pick | 43.7 [43–44] (3), lật 6 | 59.7 [58–61] (3), lật 5 | 59.0 [59–59] (3), lật 5 | 60.7 [59–62] (3), lật 5 |

Có dấu / không dấu (trung bình, 38 câu mỗi loại):

| Chế độ | fixed | semantic | vir2 | graph_vir2 |
|---|---|---|---|---|
| rules | 28.0 / 33.0 | 28.0 / 33.0 | 28.0 / 33.0 | 28.0 / 33.0 |
| auto | 32.0 / 31.0 | 32.0 / 33.0 | 33.0 / 34.0 | 33.0 / 33.0 |
| llm | 27.7 / 20.3 | 31.7 / 27.0 | 31.3 / 26.7 | 31.3 / 26.0 |
| pick | 26.0 / 17.7 | 33.7 / 26.0 | 32.7 / 26.3 | 33.7 / 27.0 |

Nhãn lỗi chính (cộng mọi lần chạy):

- rules/fixed: no_plan 9, wrong_chain 3, ambiguity 3
- rules/semantic: no_plan 9, wrong_chain 3, ambiguity 3
- rules/vir2: no_plan 9, wrong_chain 3, ambiguity 3
- rules/graph_vir2: no_plan 9, wrong_chain 3, ambiguity 3
- auto/fixed: wrong_chain 8, ambiguity 3, wrong_filter 1, scope 1
- auto/semantic: wrong_chain 8, ambiguity 3
- auto/vir2: wrong_chain 6, ambiguity 3
- auto/graph_vir2: wrong_chain 6, ambiguity 3, wrong_filter 1
- llm/fixed: wrong_chain 63, wrong_filter 11, ambiguity 6, scope 3, no_plan 1
- llm/semantic: wrong_chain 44, ambiguity 8
- llm/vir2: wrong_chain 43, ambiguity 8, wrong_filter 3
- llm/graph_vir2: wrong_chain 41, ambiguity 9, wrong_filter 3, attribute 3
- pick/fixed: wrong_chain 76, ambiguity 9, wrong_filter 6, scope 6
- pick/semantic: wrong_chain 33, ambiguity 9, wrong_filter 4, scope 3
- pick/vir2: wrong_chain 35, ambiguity 9, wrong_filter 4, scope 3
- pick/graph_vir2: wrong_chain 32, ambiguity 9, attribute 3, scope 2
