# ライセンスサーバー UAT 実施記録（ローカル Docker）

- 開始: 2026-12-24 09:27 JST
- 終了: 2026-12-24 09:34 JST
- 対象: http://127.0.0.1:8787（docker compose、コミットは実施時点の作業ツリー）
- 発行した試験ライセンスの停止: 8 件

| ID | 結果 | 証跡 | 備考 |
|---|---|---|---|
| UAT-ENV-01 | 合格 | HTTP 200 {"data": {"status": "ok"}, "ok": true} |  |
| P-01 | 合格 | HTTP 200 |  |
| UAT-ENV-02 | 合格 | HTTP 401 code=unauthorized |  |
| P-02 | 合格 | HTTP 401 |  |
| UAT-ADM-01 | 合格 | issue HTTP 201 limit=2 status=active; get HTTP 200 |  |
| UAT-ENV-03 | 合格 | JSON HTTP 200, Access への誘導なし |  |
| P-05 | 合格 | HTTP 200 |  |
| UAT-API-01 | 合格 | HTTP 200 valid=True status=active monthly_limit=0 |  |
| UAT-API-02 | 合格 | verify/usage/current HTTP 401,401,401 code=license_invalid |  |
| UAT-API-03 | 合格 | no header HTTP 400, Bearer invalid HTTP 400, code=invalid_request |  |
| UAT-API-04 | 合格 | usage HTTP 201 allowed=True used 0->1 tz=Asia/Tokyo remaining=null |  |
| UAT-API-08 | 合格 | used 1->1 after two inquiries |  |
| UAT-ADM-02 | 合格 | usage 201,201,403 code=monthly_limit_reached used=2 remaining=0 logs=2 |  |
| UAT-ADM-03 | 合格 | update HTTP 200 -> usage 201,403 code=monthly_limit_reached |  |
| UAT-ADM-04 | 合格 | issue [(400, 'invalid_request'), (400, 'invalid_request'), (400, 'invalid_request')] update [(400, 'invalid_request'), (400, 'invalid_request'), (400, 'invalid_request')]; limit stays 3; limit 0 issue HTTP 201 |  |
| UAT-ADM-07 | 合格 | suspend HTTP 200 verify=license_suspended; activate HTTP 200 verify HTTP 200 |  |
| UAT-ADM-08 | 合格 | [(401, 'unauthorized'), (401, 'unauthorized'), (401, 'unauthorized')]; target stays active |  |
| UAT-ADM-05 | 合格 | after suspend logs=3 (3 recorded) |  |
| UAT-ADM-06 | 合格 | logs HTTP 200 entries=3; monthly 2026-12 used=3 |  |
| UAT-AUTH-01 | 未実施 | ローカル Docker には Cloudflare Access がなく、開発用運営者で入るため確認できない |  |
| UAT-AUTH-02 | 未実施 | ローカル Docker には Cloudflare Access がなく、開発用運営者で入るため確認できない |  |
| UAT-AUTH-03 | 未実施 | ローカル Docker には Cloudflare Access がなく、開発用運営者で入るため確認できない |  |
| UAT-AUTH-04 | 未実施 | ローカル Docker には Cloudflare Access がなく、開発用運営者で入るため確認できない |  |
| UAT-AUTH-06 | 未実施 | ローカル Docker には Cloudflare Access がなく、開発用運営者で入るため確認できない |  |
| P-03 | 未実施 | ローカル Docker には Cloudflare Access がなく、開発用運営者で入るため確認できない |  |
| P-04 | 未実施 | ローカル Docker には Cloudflare Access がなく、開発用運営者で入るため確認できない |  |
| UAT-AUTH-05 | 未実施 | 8 時間の放置が必要。画面セッションの無操作失効は自動テストで担保 |  |
| LOCAL-CONSOLE | 合格 | 127.0.0.1 で開発用運営者として一覧 HTTP 200 | UAT 項目ではなくローカル予行の前提確認 |
| UAT-CON-01 | 合格 | 公開 ID lic_47634ffbff87b311、ライセンシー UAT-20261224-092722-01、状態 有効、発行フォームに上限欄なし |  |
| UAT-CON-02 | 合格 | コピーした値が画面のキーと一致（値は記録しない） |  |
| UAT-CON-10 | 合格 | 詳細の表示項目を確認。URL は /console/licenses/lic_47634ffbff87b311 |  |
| UAT-CON-04 | 合格 | 列=['ライセンシー', '状態', '当月の利用回数↕', '発行日時▼']。先頭行が UAT-20261224-092722-01、発行日時は新しい順 |  |
| UAT-CON-05 | 合格 | ライセンシー検索 1 件はすべて UAT-20261224-092722-01 を含む、空欄で全 77 件、キー一部で 1 件。URL に検索語・キーなし |  |
| UAT-CON-07 | 合格 | 該当なしの文言を表示 |  |
| UAT-CON-15 | 合格 | 当月 2026-12 の表示 1 回（API used=1）、2026-11 は 0 回 |  |
| UAT-CON-16 | 合格 | 期間未指定 1 件（古い順、当日 2026-12-24）、当日指定 1 件、記録のない期間は「利用はありません」 |  |
| UAT-CON-17 | 合格 | 逆順の期間で両方の文言が出て、履歴は表示されない |  |
| UAT-CON-12 | 合格 | 確認画面で停止前は有効のまま、キャンセルで有効維持、確認後に停止中 |  |
| UAT-API-06 | 合格 | 停止中の verify/usage/current は license_suspended。画面の当月回数は 1 回 |  |
| UAT-CON-06 | 合格 | 停止中 20 件はすべて停止中。検索語 UAT- と有効の組合せ 2 件 |  |
| UAT-CON-13 | 合格 | 確認なしでは再開せず、キャンセルで停止中維持、確認後に有効 |  |
| UAT-API-07 | 合格 | verify HTTP 200 usage HTTP 201 |  |
| UAT-API-05 | 合格 | monthly_limit=0、追加 usage [201, 201]、remaining=null、used=4 |  |
| UAT-CON-11 | 合格 | ライセンシーを UAT-20261224-092722-01-改 に変更 |  |
| UAT-CON-19 | 合格 | 操作順（新しい順）=['ライセンシーの変更', '再開', '停止', '発行']、運営者メールあり、変更前後あり、キーなし |  |
| UAT-CON-08 | 合格 | 発行日時 昇順 20 件・降順 20 件、利用回数で整列、移動後も sort=used を保持 |  |
| UAT-CON-14 | 合格 | 一覧・詳細・利用履歴に削除の操作なし |  |
| UAT-CON-20 | 合格 | 同じ request_id の再送 HTTP 200、ライセンシーは変わらず、変更の記録は 2 件 |  |
| UAT-CON-21 | 合格 | HTTP 404、見つからない旨を表示、内部情報なし |  |
| UAT-CON-22 | 合格 | 入力文字がそのまま表示、script 要素なし、ダイアログなし。確認後に名前を戻した |  |
| UAT-CON-03 | 合格 | 201 文字で入力誤りの文言が出て、発行されない |  |
| UAT-CON-09 | 合格 | 全 58 件中 1〜20 件、1 ページ 20 件、次へ・ページ番号・前へで移動 |  |
| UAT-CON-18 | 合格 | 公開 ID lic_bb5976726ed89ca9、記録 101 件、最初のページ 100 件、続きを表示=True |  |
| UAT-SEC-01 | 合格 | 記録した画面 URL 14 件にキー・検索語なし |  |
| UAT-SEC-02 | 合格 | CSP frame-ancestors none、X-Frame-Options=DENY |  |
| UAT-SEC-04 | 合格 | CSRF トークンなしの停止 HTTP 403、状態は有効のまま |  |
| UAT-INT-01 | 合格 | 公開 ID lic_60a31c90ef9f6c81、各段階の一致=[True, True, True, True, True, True] |  |
| UAT-SEC-06 | 合格 | 失敗応答 5 種に内部情報なし。未知パス HTTP 404 code=invalid_request |  |
| UAT-INT-02 | 合格 | 成功応答の形式一致、失敗 code=['license_invalid', 'license_suspended', 'monthly_limit_reached'] |  |
| UAT-SEC-03 | 未実施 | ローカル Docker は HTTP のみで、独自ドメインの Always Use HTTPS がない |  |
| UAT-LIM-01 | 合格 | 201=10 monthly_limit_reached=20 other=[] used=10 logs=10 |  |
| UAT-LIM-02 | 未実施 | 実施日が月初ではなく、前月の利用記録があるライセンスを当日中に用意できない |  |
| UAT-SEC-05 | 合格（再試験） | 本実行 09:27〜09:34 は 140 回の逐次要求が 60 秒の窓をまたぎ、429 を観測できなかった。09:37〜09:40 の再試験では 160 件の同時 verify のうち 429 が 40 件、61 秒後の healthz HTTP 200 | 初回は試験側の送り方が制限窓に届かなかった。製品は 121 回目以降を制限する |
