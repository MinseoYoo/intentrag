"""Pre-run exploratory requests; known scenario families, not held-out gold."""

PRODUCTS = ("sony.wf-1000xm4", "sony.wf-c500", "sony.wf-ls900n")


def make_cases():
    cases = []

    def add(group, query, grades=None, hard=None, status=None, searches=(), eligible=None):
        reference = None
        if grades is not None:
            reference = {
                "grades": dict(zip(PRODUCTS, grades)),
                "hard": dict(zip(PRODUCTS, hard or ("unknown",) * 3)),
                "status": status,
                "complete": None not in grades,
                "provenance": "pre-run assistant-authored snapshot working labels",
            }
            if eligible is not None:
                reference["eligible"] = list(eligible)
        cases.append({
            "id": f"p35-{len(cases) + 1:02d}", "group": group,
            "query": query, "searches": list(searches), "reference": reference,
            "family_independent": False,
        })

    add("scope", "귀에 꽂는 쪽은 IPX4가 필수야. 충전 케이스도 같은 등급인지는 별도로 확인해서 추천해줘.", (2, 2, 2), ("pass",) * 3, "ready")
    add("scope", "비 오는 날 케이스를 꺼내니까 이어폰 말고 충전 케이스 자체가 IPX4로 확인된 제품만 골라줘.", (None,) * 3, status="insufficient_evidence")
    add("scope", "공시 최대 연속 통화가 5.5시간 이상인 게 필수고 케이스 방수 여부는 추가 정보로만 알려줘.", (2, 0, 0), ("pass", "fail", "fail"), "ready")
    add("scope", "연속 통화 공시 최대치가 5시간 이상이어야 해. 두 기기 동시 연결은 되면 좋고 필수는 아니야.", (2, 1, 0), ("pass", "pass", "fail"), "ready")
    add("scope", "노트북과 폰에 동시에 연결하는 기능은 꼭 필요해. 케이스의 IPX4 여부는 구매 조건으로 쓰지 말고 확인만 해줘.", (2, None, 2), ("pass", "unknown", "pass"), "ready")
    add("scope", "이어폰 자체 말고 충전 케이스의 공식 연속 통화 시간이 5시간 이상으로 기재된 제품만 원해.", (None,) * 3, status="insufficient_evidence")
    add("scope", "귀에 끼는 부분은 IPX4여야 하고 통화 공시 최대치는 5시간 이상이어야 해. 케이스까지 방수일 필요는 없어.", (2, 2, 0), ("pass", "pass", "fail"), "ready")

    context = [
        ("걸어가는 야외 통화에서 바람이 불어도 상대가 내 말을 알아들었다는 구체 후기가 있는 제품을 찾아줘.", "wind walking calls other person hear voice", "outdoor windy walking microphone clarity"),
        ("통화 상대에게 들리는 목소리가 중요해. 바람 부는 상황에서 목소리가 끊기지 않았다는 실제 사용 근거로 추천해줘.", "wind blows voice does not cut out call", "windy microphone outgoing voice calls"),
        ("통화용이 아니라 바람 부는 산책길에서 음악 들을 용도야. 바람 소리가 적었다는 경험이 있는 걸 골라줘.", "walking dogs wind music little wind noise", "wind noise music listening outdoors"),
        ("지하철에서 음악을 들으면서 안내 방송도 알아듣고 싶어. 주변음 모드를 실제 그 상황에서 쓴 근거가 있어야 해.", "subway train announcements ambient mode hear", "commute station announcement transparency"),
        ("옆으로 누워 베개에 귀를 대고 쓸 거야. 일반 착용감 말고 옆잠에서 압박이나 오작동이 없었다는 근거로 골라줘.", "side sleeping pillow pressure buttons", "side sleeper comfortable accidental controls"),
        ("헬멧을 쓴 채 팟캐스트를 듣는데 버튼이 눌리면 곤란해. 헬멧 안에서 오작동 없이 쓴 사례를 확인해줘.", "helmet physical buttons pressed podcasts", "motorcycle helmet earbuds accidental controls"),
        ("윈도 노트북에서 듣다가 폰 전화가 오면 손으로 연결을 바꾸지 않고 통화하고 싶어. 동시 연결 사양만 말고 자동 전환 경험을 확인해줘.", "Windows laptop phone automatic switching", "multipoint music phone call switch manually"),
    ]
    for query, first, second in context:
        add("context", query, searches=(first, second))

    retrieval = [
        ("귓구멍이 작아서 맞는 제품 찾기가 어려워. 작은 귀에도 편하고 잘 맞았다는 구체 후기를 근거로 추천해줘.", "small ears comfortable fit", "extra small ear canal pressure fit"),
        ("집중 작업할 때 두세 시간 계속 끼려 해. 오래 써도 귀가 아프지 않았다는 시간 언급 후기가 있는 걸 찾아줘.", "hours wear comfortable ears pain", "all day four hours ears do not hurt"),
        ("러닝 중에 빠지지 않는 게 중요해. 앉아서 잘 맞는다는 얘기 말고 달리는 동안 유지됐다는 사례가 필요해.", "running stay ears fall secure", "jog run never fallen out earbuds"),
        ("HIIT처럼 움직임이 큰 운동을 해. 평소 착용감이 아니라 고강도 운동에서 고정력이 괜찮았다는 근거로 골라줘.", "HIIT high intensity workout fit stay", "interval training jumping earbuds fall out"),
        ("지하철 소리가 커서 음악을 자꾸 키우게 돼. 실제 지하철 소음을 잘 줄였다는 사용 후기가 있는 제품을 추천해줘.", "subway train noise cancelling blocked", "commute train noise hear nothing ANC"),
        ("기본으로 들어 있는 팁 그대로 오래 착용해도 편한 걸 원해. 별도 팁을 사서 해결했다는 후기는 그 조건의 근거로 쓰지 마.", "stock included tips comfortable hours", "original foam tips pain replacement Comply"),
        ("집에서 음악 들으면서 가족이 말을 걸면 알아듣고 싶어. 주변음 기능 이름 말고 대화에 도움이 됐다는 후기로 골라줘.", "ambient mode hear wife talking conversation", "transparency voices conversation hear people"),
    ]
    for query, first, second in retrieval:
        add("retrieval_gap", query, searches=(first, second))

    add("evidence_state", "공식 최대 연속 통화 시간이 12시간 이상으로 확인되는 제품만 보여줘. 없으면 없다고 해줘.", (0, 0, 0), ("fail",) * 3, "no_match")
    add("evidence_state", "공식 방수 등급에 IPX7이라고 기재된 제품만 추천해줘. IPX4 표기는 이 조건에 맞지 않아.", (0, 0, 0), ("fail",) * 3, "no_match")
    add("evidence_state", "충전 케이스가 IPX4인지 공식 자료로 확인되는 제품만 사고 싶어. 자료가 없으면 방수가 안 된다고 단정하지는 마.", (None,) * 3, status="insufficient_evidence")
    add("evidence_state", "멀티포인트를 지원하지 않는다고 공식적으로 확인된 모델만 원해. 언급 없는 모델은 미지원으로 치지 마.", (0, None, 0), ("fail", "unknown", "fail"), "insufficient_evidence")
    add("evidence_state", "노이즈캔슬링을 켠 조건에서 공식 연속 통화가 5시간 이상인 제품으로 골라줘. 켠 상태 수치가 없으면 구별해서 알려줘.", (2, None, 0), ("pass", "unknown", "fail"), "ready")
    add("evidence_state", "공식 최대 통화는 6시간 이상이 필수야. 케이스가 IPX4면 더 좋지만 그건 확인 안 돼도 구매할 수 있어.", (2, 0, 0), ("pass", "fail", "fail"), "ready")
    add("evidence_state", "공식 최대 통화 5시간 이상이면서 동시에 3시간 이하인 제품만 추천해줘. 두 조건 모두 지켜야 해.", (0, 0, 0), ("fail",) * 3, "no_match")

    add("simple", "출장용으로 공시 최대 연속 통화가 5시간 이상인 이어폰을 추천해줘.", (2, 2, 0), ("pass", "pass", "fail"), "ready")
    add("simple", "공식 최대 연속 통화 시간이 4시간 이하인 모델을 찾아줘.", (0, 0, 2), ("fail", "fail", "pass"), "ready")
    add("simple", "충전 한 번으로 가능한 공식 최대 통화 시간이 긴 순서로 두 개 추천해줘.", (2, 1, 0), ("pass",) * 3, "ready", eligible=PRODUCTS)
    add("simple", "이어폰 본체에 IPX4 등급이 공식 표기된 제품을 추천해줘.", (2, 2, 2), ("pass",) * 3, "ready")
    add("simple", "멀티포인트로 두 기기에 동시에 연결할 수 있다고 공식 확인된 모델을 골라줘.", (2, None, 2), ("pass", "unknown", "pass"), "ready")
    add("simple", "공식 최대 통화가 3시간 이상이고 5시간 이하인 범위의 제품을 원해.", (0, 2, 2), ("fail", "pass", "pass"), "ready")
    add("simple", "공시 최대 연속 통화가 5시간 이상이고 이어폰이 IPX4인 제품으로 추천해줘.", (2, 2, 0), ("pass", "pass", "fail"), "ready")
    return cases
