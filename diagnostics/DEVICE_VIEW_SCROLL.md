# デバイス選択とスクロールの検証

Live 12.4.17 Suite（2026-11-19_19ef3b958b）で、12 台のデバイスが並ぶ Drum トラックを使用した。画面左端からは 11 台目の Reverb が見えない状態で開始した。

## 再現条件

従来の処理では `focus_view("Detail/DeviceChain")` と `select_device(reverb, False)` の後、`track.view.selected_device` と macOS のフォーカスはどちらも Reverb を示した。デバイスビューは表示中だったが、画面右端に見えていたのは 8 台目の Compressor だった。第 2 引数を True にしても表示位置は変わらなかった。

隣の Echo を `select_device(echo, False)` で選び、`scroll_view` で右に 1 台進むと Reverb 全体が画面に入った。この間、`song.appointed_device` は元の Pitch を維持した。逆方向も Saturator から左に 1 台移動して Input Utility を選択できた。

## 再確認の手順

1. 長いチェーンの先頭を表示し、画面外のデバイスに割り当てたフェーダーを Shift と一緒に動かす。対象のタイトルバーとパラメーターが画面に入り、値が変わらないことを確認する。
2. 手前のデバイスに割り当てたエンコーダーを回す。画面が左に戻り、値が変わることを確認する。
3. 下部パネルを閉じた状態と、対象を折りたたんだ状態でも試す。パネルが開き、折りたたみ状態が維持されることを確認する。
4. 手動で横スクロールして、選択中のデバイスを画面外に出す。少し間を空けて同じ操作子に触れ、対象が再び見えることを確認する。

今回の Live 内の検証では Remote Script に入力を直接渡し、Shift と Fader 7、通常の Encoder 10、折りたたんだラックへの Shift と Fader 2 を確認した。Drum Rack と最後尾の Utility は表示処理を直接呼んだ。実機からの MIDI 送信は含まない。画面内に入ったかどうかは選択情報だけでは判定できないため、Live の画面も確認する。
