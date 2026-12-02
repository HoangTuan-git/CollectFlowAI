/*!
 * GlauxMascot 1.3 — linh vật cú của GlauxFlow
 * SVG + JavaScript thuần, không phụ thuộc thư viện ngoài.
 *
 *   const owl = GlauxMascot.create(el, { expression: 'idle' });
 *   owl.setState('working');         // idle | thinking | working | review | done (+ trạng thái agent)
 *   owl.setExpression('wow');        // 16 biểu cảm, xem GlauxMascot.expressions
 *   owl.play('hop');                 // hop | spin | squish | nod | dance | sleep | wave | headshake | shake
 *   owl.say('Xong rồi!', 2500);      // bong bóng thoại
 *   owl.destroy();
 */
(function (global) {
  'use strict';

  var C = { ink: '#18212B', slate: '#3A5877', slateD: '#2E4760', silver: '#A9C3DF', paper: '#F4F6F8', line: '#D6DBE2', gold: '#E8B44A', pink: '#E86A8A', ok: '#2E9E6B', warn: '#F2A23A', err: '#D9534F', tear: '#8FB9E6' };

  /* Hình dáng đo trực tiếp từ ảnh mẫu MASCOT.png (toạ độ gốc 1600px, thu nhỏ 1/4) */
  var REF = 'translate(0 30) scale(.25)';
  var BODY = 'M880 1426C854 1428 840 1427 818 1426C796 1424 770 1421 750 1418C730 1414 715 1411 698 1406C681 1400 661 1393 646 1386C631 1380 618 1372 607 1364C596 1357 587 1350 578 1340C570 1330 564 1314 556 1303C547 1292 535 1282 526 1271C518 1260 509 1248 502 1238C496 1228 492 1222 486 1208C479 1194 471 1176 466 1157C460 1138 457 1127 452 1097C446 1067 438 1004 434 978C428 952 430 962 422 941C413 920 393 876 384 850C374 824 369 810 364 788C358 766 352 742 350 715C346 688 347 643 346 626C344 609 344 620 338 613C333 606 319 594 312 585C304 576 300 570 296 561C290 552 284 538 282 528C279 518 279 507 280 499C280 491 282 487 284 482C287 477 289 473 292 469C296 465 300 461 305 458C310 454 315 452 320 450C325 448 330 446 337 446C344 445 351 445 360 446C369 446 381 450 390 450C399 451 405 451 412 450C419 450 425 448 431 446C437 443 433 448 449 436C465 426 504 395 526 380C548 364 561 356 583 344C605 333 628 322 659 310C690 298 747 280 768 272C789 264 780 266 785 262C790 257 794 255 800 246C807 237 819 215 826 205C834 195 836 191 843 186C850 180 858 174 866 172C874 169 885 167 894 168C903 170 910 172 918 178C926 185 935 195 942 205C948 215 952 229 956 239C959 249 960 258 962 267C963 276 962 285 962 291C964 297 955 294 968 305C980 316 1016 341 1035 358C1054 376 1068 391 1084 410C1099 429 1110 442 1130 475C1150 508 1186 574 1204 607C1221 640 1223 646 1232 675C1242 704 1254 739 1262 778C1271 817 1280 872 1284 908C1288 944 1288 963 1286 996C1285 1029 1280 1072 1274 1104C1269 1136 1263 1163 1254 1187C1246 1211 1238 1226 1226 1249C1212 1272 1189 1309 1176 1325C1164 1341 1161 1340 1152 1348C1143 1355 1138 1360 1122 1368C1106 1376 1083 1387 1059 1396C1035 1404 1007 1411 977 1416C947 1422 906 1425 880 1426Z';
  var MASK = 'M666 908C650 910 628 908 616 908C604 906 600 905 592 902C584 900 576 897 569 894C562 892 558 890 550 886C542 880 531 873 521 864C511 856 499 842 492 832C484 822 480 815 474 805C469 795 464 782 460 772C456 762 453 752 450 743C448 734 446 727 446 716C444 705 444 686 444 676C445 666 446 664 448 656C449 648 453 636 456 628C458 620 459 618 464 610C468 602 475 590 482 581C490 572 502 561 510 554C518 546 522 544 531 538C540 534 553 527 563 524C573 520 579 518 589 516C599 515 612 514 621 514C630 515 636 515 646 518C656 520 674 526 680 528C686 529 681 533 685 526C689 518 700 495 706 485C713 475 714 472 722 464C731 456 745 442 756 434C767 427 778 421 789 416C800 412 810 408 822 406C834 404 850 404 863 404C876 406 890 409 901 412C912 416 918 419 928 424C938 430 949 437 959 446C969 454 981 465 990 477C1000 489 1011 504 1018 518C1026 532 1033 547 1038 561C1042 575 1045 589 1046 603C1048 617 1048 632 1046 645C1045 658 1043 669 1040 681C1036 693 1029 707 1024 718C1018 729 1013 736 1004 746C996 756 983 770 971 780C959 791 946 800 932 810C918 818 903 827 889 834C875 842 869 846 848 854C827 863 785 880 762 888C739 895 726 898 710 902C694 905 682 908 666 908Z';
  var BEAK = 'M787 774C784 775 779 776 775 774C771 774 766 772 761 768C756 765 749 760 744 755C740 750 736 744 734 740C732 736 733 732 732 730C732 728 733 730 734 729C734 728 733 726 734 724C734 722 734 721 736 718C739 715 743 710 747 706C751 703 756 701 760 700C764 698 770 697 774 696C778 696 782 697 785 698C788 698 791 700 793 702C795 703 797 705 798 707C800 709 801 711 802 715C804 719 805 725 806 731C806 737 805 745 804 751C802 757 800 762 798 766C795 770 793 771 791 772C789 774 790 774 787 774Z';
  var EYE = { L: [154.2, 214.4], R: [222.2, 184.2] }, EYE_S = 0.70;
  var FACE = -24;                                   // góc nghiêng mặt nạ trong ảnh mẫu
  var PIVOT = [216, 400];                           // điểm chạm đất
  var LID = '#AEC5E0';

  /* ---------- Easing & lò xo ---------- */
  var E = {
    outCubic: function (u) { return 1 - Math.pow(1 - u, 3); },
    inOutCubic: function (u) { return u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2; },
    inOutSine: function (u) { return -(Math.cos(Math.PI * u) - 1) / 2; },
    outBack: function (u) { var c = 1.70158, c3 = c + 1; return 1 + c3 * Math.pow(u - 1, 3) + c * Math.pow(u - 1, 2); },
    spring: function (u, f, d) { return Math.exp(-(d || 5) * u) * Math.cos((f || 3) * Math.PI * u); } // dao động tắt dần, 1 -> 0
  };
  function clamp01(u) { return u < 0 ? 0 : u > 1 ? 1 : u; }
  /* Đường cong một cú nhảy: nén lấy đà -> bật lên (kéo dài) -> rơi -> nén khi đáp -> nảy lò xo */
  function hopCurve(u, h) {
    if (u < 0.18) { var a = E.outCubic(u / 0.18); return { y: 0, sy: 1 - 0.13 * a }; }
    if (u < 0.64) { var v = (u - 0.18) / 0.46, y = h * 4 * v * (1 - v); return { y: y, sy: 1 + 0.12 * Math.abs(1 - 2 * v) * (v < 0.5 ? 1 : 0.7) }; }
    var w = (u - 0.64) / 0.36; return { y: 0, sy: 1 - 0.17 * E.spring(w, 3, 5) };
  }

  function star4(s) { return 'M0 ' + (-s) + ' Q0 0 ' + s + ' 0 Q0 0 0 ' + s + ' Q0 0 ' + (-s) + ' 0 Q0 0 0 ' + (-s) + 'Z'; }
  function star5(R, r) { var p = []; for (var i = 0; i < 10; i++) { var a = -Math.PI / 2 + i * Math.PI / 5, q = i % 2 ? r : R; p.push((q * Math.cos(a)).toFixed(1) + ' ' + (q * Math.sin(a)).toFixed(1)); } return 'M' + p.join(' L') + 'Z'; }
  function heart(s) {
    var p = [[0, 14], [-22, -2], [-18, -22], [-6, -20], [-2, -19], [0, -15], [0, -13], [0, -15], [2, -19], [6, -20], [18, -22], [22, -2], [0, 14]];
    var f = function (i) { return (p[i][0] * s).toFixed(1) + ' ' + (p[i][1] * s).toFixed(1); };
    return 'M' + f(0) + ' C' + f(1) + ' ' + f(2) + ' ' + f(3) + ' C' + f(4) + ' ' + f(5) + ' ' + f(6) + ' C' + f(7) + ' ' + f(8) + ' ' + f(9) + ' C' + f(10) + ' ' + f(11) + ' ' + f(12) + 'Z';
  }
  function gear(r1, r2, n) { var p = []; for (var i = 0; i < n * 4; i++) { var a = i / (n * 4) * Math.PI * 2, r = (i % 4 < 2) ? r2 : r1; p.push((r * Math.cos(a)).toFixed(1) + ' ' + (r * Math.sin(a)).toFixed(1)); } return 'M' + p.join(' L') + 'Z'; }
  var DROP = 'M0 -12 Q9 2 0 10 Q-9 2 0 -12Z';

  /* ---------- 16 biểu cảm trên mặt nạ ---------- */
  var EXPR = {
    idle:    { label: 'Chờ',        use: 'Sẵn sàng, chờ người dùng',          eyes: 'ball',  fx: [], look: 'follow', arms: { amp: 3, spd: 1 }, motion: { sway: 2.5, swaySpd: 0.45, yawWob: 5, yawWobSpd: 0.28 } },
    happy:   { label: 'Vui vẻ',     use: 'Chào hỏi, phản hồi tích cực',       eyes: 'happy', fx: ['sparkles'], blush: 1, arms: { l: 26, r: -26, amp: 14, spd: 3.5, sync: true }, motion: { hop: 22, hopRate: 0.9, glowSpd: 3 } },
    love:    { label: 'Yêu thích',  use: 'Người dùng khen, đánh giá tốt',     eyes: 'heart', fx: ['hearts'], blush: 1, arms: { l: -26, r: 26, amp: 4, spd: 1 }, motion: { pitch: -3, sway: 4, swaySpd: 0.9, yawWob: 8, yawWobSpd: 0.9, glowSpd: 2.5 } },
    wow:     { label: 'Ngạc nhiên', use: 'Phát hiện kết quả bất ngờ',         eyes: 'wow',   fx: ['pop'], look: [0, -0.2], arms: { l: 55, r: -55, amp: 3, spd: 4 }, motion: { pitch: -6, bob: 1, glowSpd: 5 }, enter: 'hop' },
    sleepy:  { label: 'Buồn ngủ',   use: 'Không hoạt động trong thời gian dài', eyes: 'closed', fx: ['zzz'], look: [0, 0], arms: { l: -6, r: 6, amp: 1, spd: 0.5 }, motion: { pitch: 16, bob: 1.5, bobSpd: 0.5, breath: 0.035, breathSpd: 1.3, tilt: 7, sway: 2, swaySpd: 0.25, glowSpd: 0.6, glowMax: 0.4 } },
    think:   { label: 'Suy nghĩ',   use: 'Phân tích, lập kế hoạch',           eyes: 'ball', fx: ['thought'], look: [0.8, -0.9], arms: { r: 60, amp: 4, spd: 1 }, motion: { tilt: -4, bob: 2, bobSpd: 1, glowSpd: 3 } },
    error:   { label: 'Lỗi',        use: 'Tác vụ thất bại',                   eyes: 'x',     fx: ['error', 'sweat'], look: [0, 0], arms: { l: 115, r: -115, amp: 6, spd: 2.5 }, motion: { shake: 1.4, glowSpd: 7 }, enter: 'shake' },
    dizzy:   { label: 'Choáng',     use: 'Quá tải, quá nhiều yêu cầu',        eyes: 'dizzy', fx: ['orbit'], look: [0, 0], arms: { l: 30, r: -30, amp: 18, spd: 0.7 }, motion: { sway: 7, swaySpd: 0.7, bob: 2, yawWob: 18, yawWobSpd: 0.9 } },
    angry:   { label: 'Bực bội',    use: 'Bị chặn, không có quyền truy cập',  eyes: 'angry', fx: ['vein'], look: 'follow', arms: { l: -18, r: 18, amp: 4, spd: 4.5 }, motion: { pitch: 5, shake: 0.7, bob: 1.5, glowSpd: 6 } },
    wink:    { label: 'Nháy mắt',   use: 'Mẹo nhanh, gợi ý hữu ích',          eyes: ['ball', 'happy'], fx: ['twinkle'], blush: 0.6, arms: { r: -55, amp: 6, spd: 1.5 }, motion: { tilt: -5, sway: 2, swaySpd: 0.6 } },
    star:    { label: 'Ngôi sao',   use: 'Tìm ra điểm nổi bật, insight',      eyes: 'star',  fx: ['sparkles'], blush: 0.7, look: [0, -0.2], arms: { l: 120, r: -120, amp: 10, spd: 3, sync: true }, motion: { hop: 16, hopRate: 1, glowSpd: 4 } },
    loading: { label: 'Đang tải',   use: 'Chờ dữ liệu, đang xếp hàng',        eyes: 'spinner', fx: [], look: [0, 0], arms: { amp: 2, spd: 0.6 }, motion: { bob: 1.5, bobSpd: 1.2, glowSpd: 4 } },
    success: { label: 'Hoàn thành', use: 'Tác vụ đã xong',                    eyes: 'happy', fx: ['check', 'sparkles'], blush: 1, look: [0, -0.3], arms: { l: 140, r: -140, amp: 12, spd: 4, sync: true }, motion: { hop: 30, hopRate: 0.85, glowSpd: 4 } },
    cry:     { label: 'Khóc',       use: 'Xin lỗi, không thể thực hiện',      eyes: 'cry',   fx: ['tear'], look: [0, 0.4], arms: { l: -14, r: 14, amp: 3, spd: 1.5 }, motion: { pitch: 10, bob: 1.5, bobSpd: 2.6, droop: 0.03, glowSpd: 1, glowMax: 0.5 } },
    meh:     { label: 'Chán',       use: 'Độ tin cậy thấp, kết quả tạm',      eyes: 'meh',   fx: [], look: [0.7, 0.1], arms: { l: -4, r: 4, amp: 1, spd: 0.5 }, motion: { yaw: 10, pitch: 5, bob: 1, bobSpd: 0.8, tilt: 4, glowMax: 0.55 } },
    focus:   { label: 'Tập trung',  use: 'Gọi công cụ, đang xử lý',           eyes: 'focus', fx: ['gear'], look: [0, 0.3], arms: { l: 14, r: -14, amp: 10, spd: 4.5 }, motion: { pitch: 7, bob: 1.5, bobSpd: 6, glowSpd: 11 } },
    warning: { label: 'Cảnh báo',   use: 'Chờ duyệt, vượt hạn mức, cần xác nhận', eyes: 'wide', fx: ['warn'], look: [0, -0.1], arms: { l: 32, r: -32, amp: 4, spd: 2.5 }, motion: { pitch: -4, bob: 1.5, glowSpd: 5 } },
    /* GlauxFlow: nhắm mắt khi người dùng gõ mật khẩu = 'sleepy' bỏ Zzz */
    shy:     { label: 'Nhắm mắt',   use: 'Người dùng đang nhập mật khẩu',     eyes: 'closed', fx: [], look: [0, 0], arms: { l: -6, r: 6, amp: 1, spd: 0.5 }, motion: { pitch: 16, bob: 1.5, bobSpd: 0.5, breath: 0.035, breathSpd: 1.3, tilt: 7, sway: 2, swaySpd: 0.25, glowSpd: 0.6, glowMax: 0.4 } }
  };
  var ORDER = ['idle', 'happy', 'love', 'wow', 'sleepy', 'think', 'error', 'dizzy', 'angry', 'wink', 'star', 'loading', 'success', 'cry', 'meh', 'focus', 'warning', 'shy'];
  /* 4 trạng thái ứng dụng */
  var STATES = { idle: 'idle', thinking: 'think', working: 'focus', review: 'warning', done: 'success' };
  /* Trạng thái AI Agent -> biểu cảm */
  var AGENT = {
    idle: 'idle', greeting: 'happy', positive_feedback: 'love', unexpected_result: 'wow',
    inactive: 'sleepy', planning: 'think', failed: 'error', overloaded: 'dizzy',
    forbidden: 'angry', tip: 'wink', insight: 'star', waiting: 'loading',
    done: 'success', apology: 'cry', low_confidence: 'meh', tool_call: 'focus',
    /* GlauxFlow: luồng điều tra công nợ */
    case_opened: 'think', retrieval: 'loading', rule_check: 'focus', rule_block: 'wow', evidence_found: 'star',
    approval_pending: 'warning', limit_exceeded: 'warning', payment_success: 'success', system_error: 'error', insufficient_evidence: 'meh'
  };

  /* ---------- Mắt: chỉ dùng hình cơ bản ---------- */
  function eyeMarkup(style, side, gid) {
    var g = 'url(#' + gid + '-eye)', k = ' stroke="' + C.ink + '" fill="none" stroke-linecap="round" stroke-linejoin="round"';
    var ball = function (r) { return '<circle r="' + r + '" fill="' + g + '"/><circle cx="' + (-r * 0.32).toFixed(1) + '" cy="' + (-r * 0.46).toFixed(1) + '" r="' + (r * 0.26).toFixed(1) + '" fill="#F4F6F8"/>'; };
    switch (style) {
      case 'happy': return '<path d="M-23 8 Q0 -30 23 8 Q0 -8 -23 8Z" fill="' + C.ink + '"/>';
      case 'closed': return '<path d="M-23 -2 Q0 20 23 -2 Q0 7 -23 -2Z" fill="' + C.ink + '"/>';
      case 'heart': return '<g transform="translate(0 3)"><path d="' + heart(1.45) + '" fill="' + C.pink + '"/><circle cx="-10" cy="-15" r="5" fill="#FFFFFF" opacity=".75"/></g>';
      case 'wow': return ball(34) + '<circle cx="10" cy="12" r="4.5" fill="#F4F6F8" opacity=".85"/>';
      case 'x': return '<path d="M-14 -14 L14 14 M14 -14 L-14 14"' + k + ' stroke-width="8"/>';
      case 'dizzy': return '<g class="spin" data-s="' + (side < 0 ? 1 : -1) + '"><circle r="22" fill="none" stroke="' + C.ink + '" stroke-width="5" stroke-dasharray="44 14" stroke-linecap="round"/><circle r="11" fill="none" stroke="' + C.ink + '" stroke-width="5" stroke-dasharray="20 9" stroke-linecap="round"/><circle r="3" fill="' + C.ink + '"/></g>';
      case 'angry':
        return ball(27) + '<path d="' + (side < 0 ? 'M-34 -36 H34 V-1 L-34 -19Z' : 'M-34 -36 H34 V-19 L-34 -1Z') + '" fill="' + LID + '"/>';
      case 'star': return '<path d="' + star5(30, 13) + '" fill="' + C.gold + '" stroke="#C9952F" stroke-width="2" stroke-linejoin="round"/><circle cx="-7" cy="-8" r="4" fill="#FFF6DC"/>';
      case 'spinner': return '<circle r="20" fill="none" stroke="#8EA8C6" stroke-width="7"/><g class="spin" data-s="3"><circle r="20" fill="none" stroke="' + C.ink + '" stroke-width="7" stroke-dasharray="34 92" stroke-linecap="round"/></g>';
      case 'cry': return ball(27) + '<path d="' + (side < 0 ? 'M-34 -36 H34 V-21 L-34 -6Z' : 'M-34 -36 H34 V-6 L-34 -21Z') + '" fill="' + LID + '"/><rect class="stream" x="' + (side < 0 ? -16 : 4) + '" y="20" width="12" height="34" rx="6" fill="' + C.tear + '"/>';
      case 'meh': return ball(27) + '<rect x="-34" y="-36" width="68" height="34" fill="' + LID + '"/>';
      case 'focus': return ball(27) + '<rect x="-34" y="-36" width="68" height="27" fill="' + LID + '"/><rect x="-34" y="12" width="68" height="24" fill="' + LID + '"/>';
      default: return ball(27);
    }
  }
  var BLINKABLE = { ball: 1, angry: 1, cry: 1, meh: 1, focus: 1 };
  /* ---------- Hiệu ứng quanh đầu ---------- */
  var FX = {
    sparkles: {
      m: function () { return [14, 10, 9].map(function (s) { return '<path d="' + star4(s) + '" fill="' + C.gold + '"/>'; }).join(''); },
      u: function (t, g) { var P = [[300, 92], [62, 150], [352, 250]], c = g.children; for (var i = 0; i < 3; i++) c[i].setAttribute('transform', 'translate(' + P[i] + ') scale(' + (0.55 + 0.45 * Math.sin(t * 5 + i * 2.1)).toFixed(3) + ') rotate(' + (t * 40 % 360).toFixed(1) + ')'); }
    },
    twinkle: { m: function () { return '<path d="' + star4(13) + '" fill="' + C.gold + '"/>'; }, u: function (t, g) { g.firstChild.setAttribute('transform', 'translate(266 148) scale(' + (0.6 + 0.4 * Math.abs(Math.sin(t * 3))).toFixed(3) + ')'); } },
    hearts: {
      m: function () { var s = ''; for (var i = 0; i < 4; i++) s += '<path d="' + heart(0.75) + '" fill="' + C.pink + '"/>'; return s; },
      u: function (t, g) { var c = g.children; for (var i = 0; i < 4; i++) { var p = (t * 0.42 + i / 4) % 1, x = (i % 2 ? 80 : 300) + Math.sin(p * 6 + i) * 10, y = 150 - p * 140; c[i].setAttribute('transform', 'translate(' + x.toFixed(1) + ' ' + y.toFixed(1) + ') scale(' + (0.6 + 0.5 * p).toFixed(3) + ')'); c[i].setAttribute('opacity', Math.sin(p * Math.PI).toFixed(3)); } }
    },
    zzz: {
      m: function () { var s = ''; for (var i = 0; i < 3; i++) s += '<text font-family="Nunito,system-ui,sans-serif" font-weight="900" font-size="26" fill="' + C.silver + '" stroke="' + C.slate + '" stroke-width="1.5" paint-order="stroke">Z</text>'; return s; },
      u: function (t, g) { var c = g.children; for (var i = 0; i < 3; i++) { var p = (t * 0.3 + i / 3) % 1; c[i].setAttribute('transform', 'translate(' + (262 + E.inOutSine(p) * 64).toFixed(1) + ' ' + (96 - p * 90).toFixed(1) + ') scale(' + (0.6 + 0.7 * p).toFixed(3) + ') rotate(' + (-12 + 20 * p).toFixed(1) + ')'); c[i].setAttribute('opacity', Math.sin(p * Math.PI).toFixed(3)); } }
    },
    thought: {
      m: function () { return '<circle cx="306" cy="124" r="6" fill="#FFFFFF" stroke="' + C.line + '" stroke-width="2"/><circle cx="322" cy="100" r="10" fill="#FFFFFF" stroke="' + C.line + '" stroke-width="2"/><ellipse cx="360" cy="56" rx="42" ry="29" fill="#FFFFFF" stroke="' + C.line + '" stroke-width="2"/><g fill="' + C.slate + '"><circle cx="343" cy="56" r="5"/><circle cx="360" cy="56" r="5"/><circle cx="377" cy="56" r="5"/></g>'; },
      /* chấm "đang tải": mỗi chấm nảy theo easing, lệch pha */
      u: function (t, g) { var d = g.lastChild.children; for (var i = 0; i < 3; i++) { var p = ((t * 1.3 - i * 0.16) % 1 + 1) % 1, b = p < 0.4 ? Math.sin(E.inOutSine(p / 0.4) * Math.PI) : 0; d[i].setAttribute('cy', (56 - 8 * b).toFixed(2)); d[i].setAttribute('opacity', (0.45 + 0.55 * b).toFixed(2)); } g.setAttribute('transform', 'translate(0 ' + (Math.sin(t * 1.6) * 3).toFixed(2) + ')'); }
    },
    gear: {
      m: function () { return '<g><path d="' + gear(15, 21, 8) + '" fill="' + C.silver + '" stroke="' + C.slate + '" stroke-width="2.5" stroke-linejoin="round"/><circle r="6.5" fill="' + C.slate + '"/></g><g><path d="' + gear(9, 13, 7) + '" fill="' + C.paper + '" stroke="' + C.slate + '" stroke-width="2.5" stroke-linejoin="round"/><circle r="4" fill="' + C.slate + '"/></g>'; },
      u: function (t, g) { var a = t * 90 % 360; g.children[0].setAttribute('transform', 'translate(350 96) rotate(' + a.toFixed(1) + ')'); g.children[1].setAttribute('transform', 'translate(380 126) rotate(' + (10 - a * 1.4).toFixed(1) + ')'); }
    },
    check: { m: function () { return '<g><circle r="24" fill="' + C.ok + '"/><path d="M-11 1 L-3 9 L12 -8" stroke="#FFFFFF" stroke-width="6" fill="none" stroke-linecap="round" stroke-linejoin="round"/></g>'; }, u: function (t, g) { g.firstChild.setAttribute('transform', 'translate(338 92) scale(' + (1 + 0.07 * Math.sin(t * 4)).toFixed(3) + ')'); } },
    error: { m: function () { return '<g><circle r="24" fill="' + C.err + '"/><path d="M0 -12 V3" stroke="#FFFFFF" stroke-width="6" stroke-linecap="round"/><circle cy="12" r="3.6" fill="#FFFFFF"/></g>'; }, u: function (t, g) { g.firstChild.setAttribute('transform', 'translate(' + (338 + Math.sin(t * 28) * 1.6).toFixed(2) + ' 92)'); } },
    sweat: { m: function () { return '<path d="' + DROP + '" fill="' + C.silver + '" stroke="#FFFFFF" stroke-width="2"/>'; }, u: function (t, g) { var p = (t * 0.6) % 1; g.firstChild.setAttribute('transform', 'translate(256 ' + (124 + p * 34).toFixed(1) + ')'); g.firstChild.setAttribute('opacity', Math.sin(p * Math.PI).toFixed(3)); } },
    tear: {
      m: function () { return '<path d="' + DROP + '" fill="' + C.tear + '" stroke="#FFFFFF" stroke-width="1.5"/><path d="' + DROP + '" fill="' + C.tear + '" stroke="#FFFFFF" stroke-width="1.5"/>'; },
      u: function (t, g) { var X = [[152, 234], [222, 204]], c = g.children; for (var i = 0; i < 2; i++) { var p = (t * 0.8 + i * 0.5) % 1; c[i].setAttribute('transform', 'translate(' + X[i][0] + ' ' + (X[i][1] + E.inOutSine(p) * 60).toFixed(1) + ') scale(' + (0.6 + p * 0.3).toFixed(3) + ')'); c[i].setAttribute('opacity', (1 - p).toFixed(3)); } }
    },
    pop: { m: function () { return '<path d="M90 126 L72 106 M132 92 L122 68 M236 62 L244 38 M276 84 L294 66" stroke="' + C.silver + '" stroke-width="7" stroke-linecap="round"/>'; }, u: function (t, g) { g.firstChild.setAttribute('transform', 'translate(180 90) scale(' + (0.85 + 0.15 * Math.sin(t * 8)).toFixed(3) + ') translate(-180 -90)'); } },
    orbit: {
      m: function () { var s = ''; for (var i = 0; i < 3; i++) s += '<path d="' + star4(11) + '" fill="' + C.gold + '"/>'; return s; },
      u: function (t, g) { var c = g.children; for (var i = 0; i < 3; i++) { var a = t * 2.4 + i * 2.094; c[i].setAttribute('transform', 'translate(' + (176 + Math.cos(a) * 112).toFixed(1) + ' ' + (62 + Math.sin(a) * 18).toFixed(1) + ') scale(' + (0.75 + 0.25 * Math.sin(a)).toFixed(3) + ')'); } }
    },
    warn: {
      m: function () { return '<g><path d="M0 -22 L23 18 H-23Z" fill="' + C.warn + '" stroke="' + C.warn + '" stroke-width="8" stroke-linejoin="round"/><path d="M0 -7 V5" stroke="' + C.ink + '" stroke-width="5.5" stroke-linecap="round"/><circle cy="12.5" r="3.3" fill="' + C.ink + '"/></g>'; },
      u: function (t, g) { g.firstChild.setAttribute('transform', 'translate(300 92) scale(' + (1 + 0.08 * Math.abs(Math.sin(t * 3.5))).toFixed(3) + ')'); }
    },
    vein: { m: function () { return '<g stroke="' + C.err + '" stroke-width="6" stroke-linecap="round" fill="none"><path d="M-14 -4 Q-4 -4 -4 -14 M4 -14 Q4 -4 14 -4 M14 4 Q4 4 4 14 M-4 14 Q-4 4 -14 4"/></g>'; }, u: function (t, g) { g.firstChild.setAttribute('transform', 'translate(286 120) scale(' + (0.9 + 0.15 * Math.abs(Math.sin(t * 5))).toFixed(3) + ')'); } }
  };
  var FX_KEYS = Object.keys(FX);

  var styled = false;
  function injectStyle() {
    if (styled || typeof document === 'undefined') return; styled = true;
    var st = document.createElement('style');
    st.textContent = '.glx-wrap{position:relative;line-height:0}.glx-wrap>svg{width:100%;height:auto;display:block;overflow:visible;-webkit-tap-highlight-color:transparent}' +
      '.glx-wrap .glx-fx>g{transition:opacity .28s ease}' +
      '.glx-say{position:absolute;left:50%;top:0;transform:translate(-50%,-70%) scale(.92);opacity:0;transition:opacity .2s,transform .25s cubic-bezier(.34,1.56,.64,1);background:#fff;color:#18212B;font:700 15px/1.4 Nunito,system-ui,sans-serif;padding:10px 16px;border-radius:18px;box-shadow:0 8px 24px rgba(17,19,22,.2);max-width:max(84%,220px);width:max-content;pointer-events:none;text-align:center;z-index:2;text-wrap:balance}' +
      '.glx-say.on{opacity:1;transform:translate(-50%,-70%) scale(1)}' +
      '.glx-say::after{content:"";position:absolute;left:50%;bottom:-7px;width:14px;height:14px;background:#fff;transform:translateX(-50%) rotate(45deg);border-radius:3px}';
    document.head.appendChild(st);
  }

  var uid = 0;
  var MDEF = { yaw: 0, pitch: 0, yawWob: 0, yawWobSpd: 0.3, bob: 3, bobSpd: 1.2, breath: 0.012, breathSpd: 2.2, sway: 1.2, swaySpd: 0.45, tilt: 0, shake: 0, hop: 0, hopRate: 1, droop: 0, glowSpd: 1.4, glowMax: 1 };
  var ADEF = { l: 0, r: 0, amp: 0, spd: 1, sync: false };
  var DUR = { hop: 900, spin: 1400, squish: 800, nod: 900, dance: 2600, wave: 2000, headshake: 900, shake: 700 };
  /* Một bộ theo dõi con trỏ dùng chung cho mọi mascot trên trang */
  var PTR = null, ptrBound = false;
  function bindPointer() {
    if (ptrBound || typeof window === 'undefined') return; ptrBound = true;
    window.addEventListener('pointermove', function (e) { PTR = [e.clientX, e.clientY]; }, { passive: true });
    document.addEventListener('pointerleave', function () { PTR = null; });
  }
  var reduce = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;

  function Mascot(el, opts) {
    injectStyle();
    this.o = Object.assign({ expression: 'idle', follow: true, blink: true, animate: true, interactive: true, framing: 'full', antenna: false, theme: 'light', label: 'Glaux, linh vật cú của GlauxFlow', onPoke: null, onChange: null }, opts || {});
    this.id = 'glx' + (++uid);
    this.el = el;
    el.classList.add('glx-wrap');
    el.innerHTML = this._svg() + '<div class="glx-say" role="status" aria-live="polite"></div>';
    var svg = this.svg = el.querySelector('svg');
    var q = function (c) { return svg.querySelector('.' + c); };
    this.n = { shadow: q('g-shadow'), root: q('g-root'), body: q('g-body'), face: q('g-face'), eyeL: q('g-eyeL'), eyeR: q('g-eyeR'), lidL: q('g-lidL'), lidR: q('g-lidR'), blush: q('g-blush'), armL: q('g-armL'), armR: q('g-armR'), feet: q('g-feet'), ant: q('g-ant'), halo: q('g-halo'), bulb: q('g-bulb') };
    var self = this;
    this.fx = {}; FX_KEYS.forEach(function (k) { self.fx[k] = svg.querySelector('[data-fx="' + k + '"]'); });
    this.say$ = el.querySelector('.glx-say');
    this.p = Object.assign({}, MDEF); this.arm = Object.assign({}, ADEF);
    this.look = { x: 0, y: 0 }; this.actions = []; this.spins = []; this.streams = [];
    this.nextBlink = 0; this.blinkT = -1; this.swapT = -1; this.state = 'idle';
    this.t0 = (typeof performance !== 'undefined' ? performance.now() : 0);
    this.n.ant.setAttribute('display', this.o.antenna ? 'inline' : 'none');
    this._theme();
    this._apply(this.o.expression, true);
    if (this.o.follow) bindPointer(); // GlauxFlow 03/12: nhìn theo chuột không cần bật bấm (interactive)
    if (this.o.interactive) {
      bindPointer();
      this._onClick = function () { self.play('squish'); if (self.o.onPoke) self.o.onPoke(self); };
      svg.addEventListener('click', this._onClick);
      svg.style.cursor = 'pointer';
    }
    if (this.o.animate) {
      /* Tự dừng vẽ khi tab bị ẩn hoặc mascot nằm ngoài màn hình */
      this.inView = true;
      if (typeof IntersectionObserver === 'function') { this._io = new IntersectionObserver(function (en) { self.inView = en[0].isIntersecting; }); this._io.observe(svg); }
      /* GlauxFlow vá (02/12/2026): giới hạn ~30 khung hình/giây — đo trên trang Agent, vẽ 60 fps tốn ~225 ms CPU/giây
         cho một con Glaux; chuyển động chậm (thở, vẫy) nhìn không khác ở 30 fps. Báo lại bản gốc ở D:\MOMO CONTEST\MASCOT. */
      var MIN_DT = 1000 / 30 - 2;
      var loop = function (now) {
        if (!document.hidden && self.inView) { if (now - (self._lf || 0) >= MIN_DT) { self._lf = now; self._frame(now); } }
        else self.last = now;
        self.raf = requestAnimationFrame(loop);
      };
      this.raf = requestAnimationFrame(loop);
    }
    else { this._snap(); this._frame(this.t0, true); }
  }

  Mascot.prototype._svg = function () {
    var id = this.id, u = function (n) { return 'url(#' + id + '-' + n + ')'; };
    var grad = function (type, name, attrs, stops) { return '<' + type + 'Gradient id="' + id + '-' + name + '" ' + attrs + '>' + stops.map(function (s) { return '<stop offset="' + s[0] + '" stop-color="' + s[1] + '"' + (s[2] != null ? ' stop-opacity="' + s[2] + '"' : '') + '/>'; }).join('') + '</' + type + 'Gradient>'; };
    var fx = FX_KEYS.map(function (k) { return '<g data-fx="' + k + '" opacity="0">' + FX[k].m() + '</g>'; }).join('');
    /* tay: elip đo từ ảnh (toạ độ gốc) */
    var arm = function (L) {
      var a = L ? [490, 1152, 72, 118, -12] : [1268, 1030, 72, 122, 14], tr = 'rotate(' + a[4] + ' ' + a[0] + ' ' + a[1] + ')';
      return '<g class="g-arm' + (L ? 'L' : 'R') + '"><g transform="' + REF + '">' +
        '<ellipse cx="' + (a[0] + (L ? 10 : -10)) + '" cy="' + (a[1] + 4) + '" rx="' + a[2] + '" ry="' + a[3] + '" transform="' + tr + '" fill="#8C939E" opacity=".16" filter="' + u('b8') + '"/>' +
        '<ellipse cx="' + a[0] + '" cy="' + a[1] + '" rx="' + a[2] + '" ry="' + a[3] + '" transform="' + tr + '" fill="' + u(L ? 'armL' : 'armR') + '"/>' +
        '<ellipse cx="' + a[0] + '" cy="' + a[1] + '" rx="' + a[2] + '" ry="' + a[3] + '" transform="' + tr + '" fill="' + u('armV') + '"/>' +
        '<ellipse cx="' + (a[0] + (L ? 30 : -30)) + '" cy="' + (a[1] - 6) + '" rx="9" ry="' + (a[3] * 0.62).toFixed(0) + '" transform="' + tr + '" fill="#FFFFFF" opacity=".3" filter="' + u('b8') + '"/></g></g>';
    };
    var vb = this.o.framing === 'face' ? '84 100 206 168' : '10 -6 400 428';
    return '<svg class="glx" viewBox="' + vb + '" role="img" aria-label="' + this.o.label + '" xmlns="http://www.w3.org/2000/svg"><defs>' +
      grad('radial', 'body', 'gradientUnits="userSpaceOnUse" cx="560" cy="520" r="1050"', [[0, '#F8F8F9'], [0.35, '#EAEBED'], [0.7, '#DDDEE1'], [1, '#C5C8CE']]) +
      grad('linear', 'armL', 'x1="0" y1="0" x2="1" y2="0"', [[0, '#D3D5D9'], [0.4, '#DDDEE1'], [0.74, '#E9EAEC'], [0.9, '#E0E1E4'], [1, '#CDD0D5']]) +
      grad('linear', 'armR', 'x1="1" y1="0" x2="0" y2="0"', [[0, '#D3D5D9'], [0.4, '#DDDEE1'], [0.74, '#E9EAEC'], [0.9, '#E0E1E4'], [1, '#CDD0D5']]) +
      grad('linear', 'armV', 'x1="0" y1="0" x2="0" y2="1"', [[0, '#FFFFFF', 0.35], [0.5, '#FFFFFF', 0], [1, '#8C939E', 0.18]]) +
      grad('linear', 'mask', 'gradientUnits="userSpaceOnUse" x1="470" y1="430" x2="1030" y2="900"', [[0, '#BED4EE'], [1, '#9BB5D2']]) +
      grad('radial', 'eye', 'cx=".4" cy=".35" r=".75"', [[0, '#27323F'], [1, '#18212B']]) +
      grad('radial', 'beak', 'cx=".35" cy=".3" r=".9"', [[0, '#FFFFFF'], [0.6, '#EEF0F3'], [1, '#C7CCD4']]) +
      grad('linear', 'feet', 'x1="0" y1="0" x2=".3" y2="1"', [[0, '#BCD2EA'], [1, '#9AB5D4']]) +
      grad('radial', 'bulb', 'cx=".38" cy=".34" r=".8"', [[0, '#FFFFFF'], [0.45, '#E4F1FF'], [1, '#8FB4DA']]) +
      grad('radial', 'halo', 'cx=".5" cy=".5" r=".5"', [[0, '#DDF0FF', 0.95], [0.45, '#A9C3DF', 0.45], [1, '#A9C3DF', 0]]) +
      '<filter id="' + id + '-b20" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="20"/></filter>' +
      '<filter id="' + id + '-b8" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="8"/></filter>' +
      '<filter id="' + id + '-b4" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="4"/></filter>' +
      '<filter id="' + id + '-b2" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="2.5"/></filter>' +
      '<clipPath id="' + id + '-mclip"><path d="' + MASK + '"/></clipPath><clipPath id="' + id + '-bclip"><path d="' + BODY + '"/></clipPath><clipPath id="' + id + '-bclip4"><path transform="' + REF + '" d="' + BODY + '"/></clipPath></defs>' +
      '<g class="g-shadow"><ellipse class="g-shadow-e" cx="216" cy="403" rx="84" ry="10" filter="' + u('b4') + '"/></g>' +
      '<g class="g-root">' +
      '<g class="g-feet"><g transform="' + REF + '"><ellipse cx="811" cy="1438" rx="73" ry="38" fill="' + u('feet') + '"/><ellipse cx="979" cy="1431" rx="73" ry="38" fill="' + u('feet') + '"/></g></g>' +
      '<g class="g-body">' +
      '<g class="g-ant" display="none"><path d="M160 114 Q149 94 145 74" stroke="#C6C9CF" stroke-width="6" fill="none" stroke-linecap="round"/><path d="M159 112 Q148 94 144 76" stroke="#FFFFFF" stroke-width="2.5" fill="none" stroke-linecap="round" opacity=".9"/>' +
      '<circle class="g-halo" cx="143" cy="66" r="26" fill="' + u('halo') + '"/><circle class="g-bulb" cx="143" cy="66" r="10" fill="' + u('bulb') + '"/><circle cx="139.5" cy="62.5" r="3" fill="#FFFFFF"/></g>' +
      '<g transform="' + REF + '"><path d="' + BODY + '" fill="' + u('body') + '"/>' +
      '<g clip-path="url(#' + id + '-bclip)"><path d="' + BODY + '" fill="none" stroke="#9AA3B0" stroke-width="60" opacity=".25" filter="' + u('b20') + '" transform="translate(-30 -20)"/></g></g>' +
      '<g clip-path="url(#' + id + '-bclip4)"><g class="g-face"><g transform="' + REF + '"><g clip-path="url(#' + id + '-mclip)"><path d="' + MASK + '" fill="' + u('mask') + '"/>' +
      '<path d="' + MASK + '" fill="none" stroke="#5E7894" stroke-width="14" opacity=".3" filter="' + u('b8') + '" transform="translate(3 6)"/></g></g>' +
      '<g class="g-blush" opacity="0"><ellipse cx="154.8" cy="240.5" rx="12" ry="6" transform="rotate(' + FACE + ' 154.8 240.5)" fill="#F3A6B8" opacity=".8" filter="' + u('b2') + '"/><ellipse cx="241" cy="202" rx="12" ry="6" transform="rotate(' + FACE + ' 241 202)" fill="#F3A6B8" opacity=".8" filter="' + u('b2') + '"/></g>' +
      '<g class="g-eyeL"><g class="g-lidL"></g></g><g class="g-eyeR"><g class="g-lidR"></g></g>' +
      '<g transform="' + REF + '"><path d="' + BEAK + '" fill="#18212B" opacity=".3" filter="' + u('b4') + '" transform="translate(-6 8)"/><path d="' + BEAK + '" fill="' + u('beak') + '"/></g>' +
      '</g></g>' + arm(true) + arm(false) + '</g>' +
      '<g class="glx-fx">' + fx + '</g></g></svg>';
  };

  Mascot.prototype._apply = function (key, immediate) {
    var e = EXPR[key] || EXPR.idle;
    this.key = EXPR[key] ? key : 'idle';
    this.T = Object.assign({}, MDEF, e.motion || {});
    if (reduce) { this.T.hop *= 0.5; this.T.shake *= 0.5; this.T.bob *= 0.6; this.T.sway *= 0.6; }
    this.AT = Object.assign({}, ADEF, e.arms || {});
    this.lookMode = e.look || 'follow';
    for (var k in this.fx) this.fx[k].setAttribute('opacity', e.fx.indexOf(k) >= 0 ? '1' : '0');
    this.fxOn = e.fx.slice();
    if (immediate) this._markup(e);
    else { this.pending = e; this.swapT = performance.now(); if (e.enter) this.play(e.enter); }
    if (this.o.onChange) this.o.onChange(this.key, this);
  };

  Mascot.prototype._markup = function (e) {
    var eyes = Array.isArray(e.eyes) ? e.eyes : [e.eyes, e.eyes];
    this.n.lidL.innerHTML = eyeMarkup(eyes[0], -1, this.id);
    this.n.lidR.innerHTML = eyeMarkup(eyes[1], 1, this.id);
    this.blinkL = !!BLINKABLE[eyes[0]]; this.blinkR = !!BLINKABLE[eyes[1]];
    this.spins = Array.prototype.slice.call(this.svg.querySelectorAll('.g-face .spin'));
    this.streams = Array.prototype.slice.call(this.svg.querySelectorAll('.g-face .stream'));
    this.n.blush.setAttribute('opacity', String(e.blush || 0));
  };

  Mascot.prototype._snap = function () {
    Object.assign(this.p, this.T); Object.assign(this.arm, this.AT);
    if (Array.isArray(this.lookMode)) { this.look.x = this.lookMode[0]; this.look.y = this.lookMode[1]; }
  };

  Mascot.prototype._frame = function (now, still) {
    var t = (now - this.t0) / 1000;
    var dt = Math.min(0.05, Math.max(0, (now - (this.last || now)) / 1000)); this.last = now;
    var k = still ? 1 : 1 - Math.pow(0.002, dt), p = this.p, T = this.T, a = this.arm, AT = this.AT, key, i;
    for (key in T) p[key] += (T[key] - p[key]) * k;
    for (key in AT) { if (key === 'sync') a.sync = AT.sync; else a[key] += (AT[key] - a[key]) * k; }

    /* Hành động một lần, tất cả đều có easing */
    var up = 0, sq = 1, shakeX = 0, pitchA = 0, yawA = 0, wave = 0, spinA = 0, danceX = 0, danceR = 0, armBoost = 0;
    this.actions = this.actions.filter(function (ac) {
      var u = (now - ac.t) / ac.d; if (u >= 1) return false; if (u < 0) return true;
      switch (ac.type) {
        case 'hop': var h = hopCurve(u, 56); up += h.y; sq *= h.sy; break;
        case 'spin': var e = E.inOutCubic(u); spinA = e * 360; up += Math.sin(Math.PI * e) * 28; if (u > 0.82) sq *= 1 - 0.1 * E.spring((u - 0.82) / 0.18, 2, 4); break;
        case 'squish': sq *= 1 - 0.2 * E.spring(u, 4, 4.5); break;
        case 'nod': pitchA += Math.max(0, Math.sin(E.inOutSine(u) * Math.PI * 4)) * 22 * (1 - E.outCubic(u) * 0.7); break;
        case 'headshake': yawA += Math.sin(E.inOutSine(u) * Math.PI * 6) * 32 * (1 - E.outCubic(u) * 0.8); break;
        case 'shake': shakeX += Math.sin(u * Math.PI * 8) * 10 * (1 - E.outCubic(u)); break;
        case 'wave': wave = E.inOutSine(clamp01(u * 5)) * (u > 0.85 ? E.inOutSine((1 - u) / 0.15) : 1); break;
        case 'dance':
          var env = Math.sin(Math.PI * E.inOutSine(u)), beat = u * 8, ph = beat % 1;
          danceX += Math.sin(beat * Math.PI) * 22 * env;
          danceR += Math.sin(beat * Math.PI) * 5 * env;
          yawA += Math.sin(beat * Math.PI) * 26 * env;
          var bh = hopCurve(ph, 14 * env); up += bh.y; sq *= 1 + (bh.sy - 1) * env;
          armBoost = env * (Math.floor(beat) % 2 ? 1 : -1);
          break;
      }
      return true;
    });

    /* Nhảy theo nhịp (vui vẻ, hoàn thành, ngôi sao) cũng dùng đường cong có nén/giãn */
    if (p.hop > 0.5) { var hc = hopCurve((t * p.hopRate) % 1, p.hop); up += hc.y; sq *= hc.sy; }
    var bobY = Math.sin(t * p.bobSpd * Math.PI) * p.bob, x = shakeX + danceX + Math.sin(t * 38) * p.shake;
    this.n.root.setAttribute('transform', 'translate(' + x.toFixed(2) + ' ' + (bobY - up).toFixed(2) + ')');
    var ss = Math.max(0.5, 1 - up / 100);
    this.n.shadow.setAttribute('transform', 'translate(' + (216 + x).toFixed(1) + ' 403) scale(' + ss.toFixed(3) + ' 1) translate(-216 -403)');
    this.n.shadow.setAttribute('opacity', ss.toFixed(3));

    var sy = (1 + Math.sin(t * p.breathSpd) * p.breath - p.droop) * sq, sx = 1 + (1 - sy) * 0.75;
    var rot = p.sway * Math.sin(t * p.swaySpd * Math.PI) + danceR;
    /* Ánh nhìn theo chuột */
    var lx = 0, ly = 0, m = this.lookMode;
    if (Array.isArray(m)) { lx = m[0]; ly = m[1]; }
    /* GlauxFlow 03/12: mắt nhìn theo chuột chỉ cần `follow` (bỏ điều kiện `interactive`) ⇒ có Glaux nhìn theo con trỏ
       mà KHÔNG bật bấm-nhảy-chào (interactive). Chuột ở đâu trên trang mắt cũng nhìn về đó. */
    else if (m === 'follow' && this.o.follow && PTR) {
      var r = this.svg.getBoundingClientRect();
      if (r.width) { lx = Math.max(-1, Math.min(1, (PTR[0] - (r.left + r.width / 2)) / (r.width * 0.9))); ly = Math.max(-1, Math.min(1, (PTR[1] - (r.top + r.height * 0.44)) / (r.height * 0.9))); }
    } else if (m === 'follow' && !still) { lx = Math.sin(t * 0.37) * 0.35; ly = Math.sin(t * 0.23) * 0.15; }
    var kl = still ? 1 : 1 - Math.pow(0.0005, dt);
    this.look.x += (lx - this.look.x) * kl; this.look.y += (ly - this.look.y) * kl;
    var ex = this.look.x * 2.5, ey = this.look.y * 2;
    this.n.eyeL.setAttribute('transform', 'translate(' + (EYE.L[0] + ex).toFixed(2) + ' ' + (EYE.L[1] + ey).toFixed(2) + ') rotate(' + FACE + ') scale(' + EYE_S + ')');
    this.n.eyeR.setAttribute('transform', 'translate(' + (EYE.R[0] + ex).toFixed(2) + ' ' + (EYE.R[1] + ey).toFixed(2) + ') rotate(' + FACE + ') scale(' + EYE_S + ')');

    /* Hệ 3D: yaw (quay ngang), pitch (cúi/ngẩng), roll (nghiêng). Thân tròn giữ khối và hướng sáng;
       mặt, cánh, chân, ăng-ten trượt trên bề mặt thân theo góc quay rồi khuất sau thân. */
    var yaw = spinA + yawA + p.yaw + p.yawWob * Math.sin(t * p.yawWobSpd * Math.PI) + this.look.x * 14;
    var pitch = pitchA + p.pitch + this.look.y * 9;
    var th = yaw * Math.PI / 180, cs = Math.cos(th), sn = Math.sin(th), pr = pitch * Math.PI / 180;
    var sp = spinA ? 'translate(208 240) scale(' + (0.93 + 0.07 * cs * cs).toFixed(4) + ' 1) translate(-208 -240) ' : '';
    var faceDx = 112 * sn, faceDy = 95 * Math.sin(pr), faceSx = Math.max(0.04, cs), faceSy = Math.max(0.3, Math.cos(pr)), faceOp = clamp01((cs + 0.08) / 0.3);
    var side = function (phi, rad) { return { dx: rad * (Math.sin(phi + th) - Math.sin(phi)), op: clamp01((Math.cos(phi + th) + 0.05) / 0.22), sx: 0.75 + 0.25 * Math.abs(Math.sin(phi + th)) }; };
    var wL = side(-1.3, 108), wR = side(1.3, 108);
    this.n.feet.setAttribute('transform', 'translate(' + (34 * sn).toFixed(2) + ' 0)');
    this.n.body.setAttribute('transform', sp + 'rotate(' + rot.toFixed(2) + ' 216 400) translate(216 400) scale(' + sx.toFixed(4) + ' ' + sy.toFixed(4) + ') translate(-216 -400)');
    this.n.face.setAttribute('transform', 'translate(' + faceDx.toFixed(2) + ' ' + faceDy.toFixed(2) + ') translate(190 200) scale(' + faceSx.toFixed(3) + ' ' + faceSy.toFixed(3) + ') translate(-190 -200) rotate(' + p.tilt.toFixed(2) + ' 190 200)');
    this.n.face.setAttribute('opacity', faceOp.toFixed(3));

    /* Ăng-ten: lắc trễ theo thân, quầng sáng thở chậm (nhanh hơn khi làm việc) */
    var antR = Math.sin(t * 1.7) * 3 - rot * 1.2 + (1 - sq) * 40;
    this.n.ant.setAttribute('transform', 'translate(' + (70 * sn).toFixed(2) + ' ' + (30 * Math.sin(pr)).toFixed(2) + ') rotate(' + antR.toFixed(2) + ' 160 112)');
    var gl = (0.5 + 0.5 * Math.sin(t * p.glowSpd)) * p.glowMax;
    this.n.halo.setAttribute('opacity', (0.25 + 0.75 * gl).toFixed(3));
    this.n.halo.setAttribute('r', (20 + 10 * gl).toFixed(2));
    this.n.bulb.setAttribute('opacity', (0.75 + 0.25 * gl).toFixed(3));

    /* Chớp mắt ngẫu nhiên mỗi 2–4 giây (thỉnh thoảng chớp đôi) */
    var s = 1;
    if (!still && this.o.blink) {
      if (now > this.nextBlink) { this.blinkT = now; this.nextBlink = now + 2000 + Math.random() * 2000; if (Math.random() < 0.15) this.nextBlink = now + 280; }
      var bu = (now - this.blinkT) / 180; if (bu >= 0 && bu < 1) s = 1 - 0.92 * Math.sin(E.inOutSine(bu) * Math.PI);
    }
    var sL = this.blinkL ? s : 1, sR = this.blinkR ? s : 1;
    if (this.swapT >= 0) {
      var su = (now - this.swapT) / 240;
      if (su >= 0.5 && this.pending) { this._markup(this.pending); this.pending = null; }
      var sw = su < 0.5 ? 1 - 0.9 * E.outCubic(su * 2) : 0.1 + 0.9 * E.outBack(clamp01((su - 0.5) * 2));
      sL = Math.min(sL, sw); sR = Math.min(sR, sw); if (su >= 1) this.swapT = -1;
    }
    this.n.lidL.setAttribute('transform', 'scale(1 ' + sL.toFixed(3) + ')');
    this.n.lidR.setAttribute('transform', 'scale(1 ' + sR.toFixed(3) + ')');
    for (i = 0; i < this.spins.length; i++) this.spins[i].setAttribute('transform', 'rotate(' + ((t * 120 * (+this.spins[i].getAttribute('data-s'))) % 360).toFixed(1) + ')');
    for (i = 0; i < this.streams.length; i++) this.streams[i].setAttribute('height', (26 + 10 * Math.sin(t * 6 + i)).toFixed(1));

    /* Tay: dao động theo sóng sin (đã mượt), cộng thêm vẫy tay và nhảy múa */
    var w = Math.sin(t * a.spd * Math.PI);
    var aL = a.l + a.amp * w, aR = a.r - a.amp * (a.sync ? w : -w);
    if (armBoost) { aL += 90 * Math.max(0, armBoost); aR -= 90 * Math.max(0, -armBoost); }
    if (wave) aR = aR * (1 - wave) + (-138 + Math.sin(t * 16) * 22) * wave;
    this.n.armL.setAttribute('transform', 'translate(' + wL.dx.toFixed(2) + ' 0) translate(122 292) scale(' + wL.sx.toFixed(3) + ' 1) translate(-122 -292) rotate(' + aL.toFixed(2) + ' 122 292)');
    this.n.armR.setAttribute('transform', 'translate(' + wR.dx.toFixed(2) + ' 0) translate(318 262) scale(' + wR.sx.toFixed(3) + ' 1) translate(-318 -262) rotate(' + aR.toFixed(2) + ' 318 262)');
    this.n.armL.setAttribute('opacity', wL.op.toFixed(3)); this.n.armR.setAttribute('opacity', wR.op.toFixed(3));

    for (i = 0; i < FX_KEYS.length; i++) { var fk = FX_KEYS[i]; if (!still || this.fxOn.indexOf(fk) >= 0) FX[fk].u(t, this.fx[fk]); }
  };

  /* ---------- API ---------- */
  Mascot.prototype.setExpression = function (key) {
    if (key === this.key && !this.pending) return this;
    this._apply(key, !this.o.animate);
    if (!this.o.animate) { this._snap(); this._frame(this.t0, true); }
    return this;
  };
  /* setState: trạng thái ứng dụng (idle | thinking | working | done), trạng thái agent, hoặc tên biểu cảm */
  Mascot.prototype.setState = function (state) {
    this.state = state;
    var key = STATES[state] || AGENT[state] || state;
    this.setExpression(key);
    if (state === 'done') this.play('hop');
    return this;
  };
  Mascot.prototype.setAgentState = Mascot.prototype.setState;
  Mascot.prototype.play = function (type) {
    if (type === 'jump') type = 'hop';
    if (type === 'sleep') { this.state = 'sleep'; return this.setExpression('sleepy'); }   // vòng lặp ngủ: thở chậm, Zzz, đèn mờ
    var d = DUR[type];
    /* Động tác do người dùng hoặc hệ thống gọi luôn được phát; chế độ giảm chuyển động chỉ làm dịu chuyển động nền */
    if (d) this.actions.push({ type: type, t: performance.now(), d: d });
    return this;
  };
  Mascot.prototype.say = function (text, ms) {
    var el = this.say$; clearTimeout(this._sayT);
    if (!text) { el.classList.remove('on'); return this; }
    el.textContent = text; el.classList.add('on');
    this._sayT = setTimeout(function () { el.classList.remove('on'); }, ms || 2600);
    return this;
  };
  /* Nền sáng: bóng đổ tối. Nền tối: quầng sáng xanh bạc thay cho bóng (bóng đen sẽ chìm vào nền) */
  Mascot.prototype._theme = function () {
    var e = this.svg.querySelector('.g-shadow-e'), dark = this.o.theme === 'dark';
    e.setAttribute('fill', dark ? '#A9C3DF' : '#0B1520'); e.setAttribute('opacity', dark ? '.35' : '.5');
  };
  Mascot.prototype.set = function (name, value) {
    this.o[name] = value;
    if (name === 'antenna') this.n.ant.setAttribute('display', value ? 'inline' : 'none');
    if (name === 'theme') this._theme();
    if (name === 'follow' && value) bindPointer();
    return this;
  };
  Mascot.prototype.destroy = function () {
    cancelAnimationFrame(this.raf); clearTimeout(this._sayT);
    if (this._io) this._io.disconnect();
    if (this._onClick) this.svg.removeEventListener('click', this._onClick);
    this.el.innerHTML = ''; this.el.classList.remove('glx-wrap');
  };

  global.GlauxMascot = {
    version: '1.3.0',
    create: function (el, opts) { return new Mascot(el, opts); },
    expressions: ORDER.map(function (k) { return { key: k, label: EXPR[k].label, use: EXPR[k].use }; }),
    core: ORDER.slice(0, 16),
    states: Object.keys(STATES).map(function (s) { return { state: s, expression: STATES[s] }; }),
    agentStates: Object.keys(AGENT).map(function (s) { return { state: s, expression: AGENT[s] }; }),
    actions: ['hop', 'spin', 'squish', 'nod', 'dance', 'sleep', 'wave', 'headshake', 'shake'],
    easing: E
  };
})(typeof window !== 'undefined' ? window : typeof globalThis !== 'undefined' ? globalThis : this);

/* ES module */
const GlauxMascot = globalThis.GlauxMascot;
export default GlauxMascot;
export { GlauxMascot };
