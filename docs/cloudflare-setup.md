# 納品後の Cloudflare セットアップ

この文書は、ライセンスサーバーを受け取った側が、自分の Cloudflare アカウントへ載せ、運用を始めるための手順です。コマンドはリポジトリのルートで実行します。

画面付きの手順は [cloudflare-setup-manual.html](cloudflare-setup-manual.html) と [cloudflare-setup-manual.md](cloudflare-setup-manual.md) にあります。

現在の `wrangler.jsonc` にある `database_id` は、最初のデプロイに使ったアカウントの D1 を指します。別のアカウントへ載せる場合は、必ず自分のアカウントで D1 を作り直し、ID を置き換えてください。

## 用意するもの

| 項目 | 内容 |
|------|------|
| Cloudflare アカウント | Free プランで開始できます。Workers、D1、管理画面を使う場合は Zero Trust（Access）を使います |
| ログイン | ブラウザで Cloudflare に入れること。デプロイ作業をするマシンで `uv run pywrangler login` を実行します |
| ツール | [uv](https://docs.astral.sh/uv/) と Node.js 24（npm 11）。依存関係はリポジトリの lock ファイルから入ります |
| 公開先 | 当面は `workers.dev` で公開できます。独自ドメインを使う場合は、そのドメインを Cloudflare のゾーンとして有効にします |
| 管理画面の運営者 | Access で許可するメールアドレスまたはグループ。多要素認証を IdP 側で必須にします |

Secret の値、API トークン、ライセンスキーは、この文書にもリポジトリにも書きません。

## 1. アカウントを用意する

1. [Cloudflare のサインアップ](https://dash.cloudflare.com/sign-up) でアカウントを作り、メールアドレスの確認を済ませます。
2. ダッシュボードで Workers が使えることを確認します。Free プランで使えます。
3. 管理画面を使う場合は、左メニューの **Zero Trust** を一度開き、無料プランを有効にします。チーム名は任意です。自動で付いた名前のままで使えます。チームドメインは `https://<team>.cloudflareaccess.com` の形です。

Free プランの目安は次のとおりです。上限を超えると、その日の要求がエラーになります。日次の上限は UTC 0 時に戻ります。

| 機能 | Free の目安 |
|------|-------------|
| Workers | 1 日 10 万リクエスト、1 要求あたり CPU 10 ms |
| D1 | データベース 10 個まで、1 データベースあたり 500 MB |
| Access | サインインした運営者 1 人につき 1 座席。Free は 50 座席まで |

## 2. 作業マシンをアカウントに接続する

```sh
uv sync
npm ci
uv run pywrangler login
uv run pywrangler whoami
```

`whoami` に、これから使うアカウント名が出ることを確認します。CI から操作する場合は、対話ログインの代わりに環境変数 `CLOUDFLARE_API_TOKEN` を使います。トークンには Workers と D1 を編集できる権限が必要です。

## 3. 公開先を決める

### workers.dev で公開する場合

アカウントに `workers.dev` のサブドメインがまだ無いと、デプロイ時に登録を求められます。登録後の URL は次の形です。

```text
https://holter-analysis-assist-license-server.<サブドメイン>.workers.dev
```

`wrangler.jsonc` は次の状態にします。

```jsonc
"workers_dev": true,
"preview_urls": false
```

`workers.dev` で公開するときの注意です。

- 初回は証明書の準備に数分かかることがあります。その間、HTTPS の接続は失敗します。
- HTTP でも応答します。独自ドメインのゾーンで有効にする Always Use HTTPS は、`workers.dev` には効きません。
- Browser Integrity Check が常に有効です。クライアントは、自分のアプリ名が分かる `User-Agent` を付けて呼び出してください。
- 管理画面の Access はホスト名で保護します。`workers.dev` でも `/console` を対象にできますが、本番の運用では独自ドメインを推奨します。

### 独自ドメインで公開する場合

1. ドメインを用意します。Cloudflare Registrar で買うか、他社で取得したドメインのネームサーバーを Cloudflare に向けます。`.jp` と `.co.jp` は Cloudflare Registrar では扱えませんが、ネームサーバーを向ければ使えます。
2. ゾーンの状態が Active になるまで待ちます。
3. ゾーンの **SSL/TLS** で **Always Use HTTPS** を有効にします。
4. `wrangler.jsonc` にカスタムドメインを追加し、`workers.dev` を無効にします。ホスト名は実際のものに置き換えます。

```jsonc
"routes": [
  { "pattern": "license.example.com", "custom_domain": true }
],
"workers_dev": false,
"preview_urls": false
```

公開に使うホスト名に CNAME レコードが既にある場合は、カスタムドメインを付ける前に外します。

## 4. D1 を作る

同じアカウントで既に作ってあるデータベースを使う場合は、作り直さず、その `database_id` を使います。

新しいアカウントでは次を実行します。

```sh
uv run pywrangler d1 create holter-analysis-assist-license
```

表示された `database_id` で、`wrangler.jsonc` の値を置き換えます。バインディング名は `DB` のままにします。

```jsonc
"binding": "DB",
"database_name": "holter-analysis-assist-license",
"database_id": "<表示された ID>",
"migrations_dir": "migrations"
```

## 5. レート制限の番号を確認する

`wrangler.jsonc` の `ratelimits.namespace_id` は、同じ Cloudflare アカウントの中で他の Worker と重ならない値にします。初期値は `"1001"` です。重なる場合は別の整数の文字列に変えます。

API と管理画面は、この制限を共有します。送信元 IP ごとに 60 秒あたり 120 回です。

## 6. マイグレーションを適用する

```sh
uv run pywrangler d1 migrations apply DB --remote
```

未適用のものだけが、`0001`、`0002` の順に入ります。コードを更新して新しいマイグレーションが増えたときも、デプロイの前に同じコマンドを実行します。

## 7. Secret を登録する

値は十分に長いランダム値にします。生成例です。

```sh
openssl rand -hex 32
```

```sh
uv run pywrangler secret put ADMIN_API_TOKEN
uv run pywrangler secret put CONSOLE_SESSION_SECRET
```

- `ADMIN_API_TOKEN`: 管理 API の Bearer トークン。クライアントへ配る値ではありません。保管場所を決め、必要な人だけが読めるようにします。
- `CONSOLE_SESSION_SECRET`: 管理画面のセッション Cookie の署名鍵。32 バイト以上にします。
- `CONSOLE_DEV_OPERATOR_EMAIL` は登録しません。ローカル開発専用です。

Secret は `wrangler.jsonc` の `vars` や、git に入るファイルへ書かないでください。

## 8. デプロイする

```sh
uv run pywrangler deploy
```

成功すると、公開 URL が表示されます。Secret を後から変えた場合も、必要な操作は Secret の再登録です。`ACCESS_TEAM_DOMAIN` や `ACCESS_AUD`、ドメインの設定を変えたときは、もう一度デプロイします。

## 9. API を確認する

`<公開URL>` を、デプロイ時に表示された URL に置き換えます。

```sh
curl -fsS -A 'license-setup-check/1.0' <公開URL>/healthz
```

`{"ok":true,"data":{"status":"ok"}}` が返れば起動しています。

続けて、管理トークンなしの管理 API が 401 になることを確認します。

```sh
curl -sS -o /dev/null -w '%{http_code}\n' -A 'license-setup-check/1.0' \
  -X POST <公開URL>/v1/admin/licenses \
  -H 'Content-Type: application/json' \
  -d '{"monthly_limit":1}'
```

通し確認が必要なときだけ、次を実行します。確認用のライセンスが本番データベースに作られます。出力のライセンスキーは伏せられます。

```sh
BASE_URL=<公開URL> ADMIN_API_TOKEN='<登録したトークン>' bash scripts/smoke_flow.sh
```

クライアントアプリは、次の呼び出しを使います。ライセンスキーは `Authorization: Bearer <ライセンスキー>` で送り、URL には含めません。

| メソッド | パス | 内容 |
|---------|------|------|
| POST | `/v1/licenses/verify` | ライセンスの有効性を確認する |
| POST | `/v1/usage` | 推論利用を 1 回記録する |
| GET | `/v1/usage/current` | 当月の利用状況を返す |

## 10. 管理画面を有効にする

Access の値が空のあいだ、`/console` は 503（「管理画面が設定されていません」）を返します。画面付きの手順は [cloudflare-setup-manual.md](cloudflare-setup-manual.md) の第 7 章から第 11 章にあります。

1. Cloudflare Zero Trust で、Access のセルフホストアプリケーションを作ります。Worker の **Access** タブにある全体保護は使いません。全体保護にすると `/v1/*` もサインイン必須になります。
2. `workers.dev` はゾーンの一覧に出ないため、公開ホスト名は **カスタム入力に切り替える** を使います。対象は次の 2 つです。`/console/*` は `/console/assets/*` を含みます。`/console` 自身は `/console/*` に含まれないため、両方を入れます。

```text
holter-analysis-assist-license-server.<サブドメイン>.workers.dev/console
holter-analysis-assist-license-server.<サブドメイン>.workers.dev/console/*
```

3. `/v1/*`、`/healthz`、ホスト名全体は対象に含めません。
4. ポリシーは **許可** にし、含める条件を **メール** にして、運営者のメールアドレスを入れます。入力後に Enter を押すと、アドレスが選択済みの項目になります。
5. Access のセッション期間を 24 時間にします。画面側の無操作による失効は、これとは別に 8 時間です。
6. アプリケーションの **追加設定** にある AUD タグを控えます。
7. `wrangler.jsonc` の `vars` を設定し、もう一度デプロイします。

```jsonc
"vars": {
  "ACCESS_TEAM_DOMAIN": "https://<team>.cloudflareaccess.com",
  "ACCESS_AUD": "<アプリケーションの AUD タグ>"
}
```

```sh
uv run pywrangler deploy
```

確認します。

- サインインしていない状態で `/console` を開くと、Access のログインへ送られる。
- 許可した運営者で入ると、メニューに自分のメールアドレスが表示される。
- `/console/assets/*` も、サインイン前は Access のログインへ送られる。
- `/v1/licenses/verify` は Access なしで、これまでどおり使える。

### このアカウントで実施した設定

2026 年 12 月 11 日に、次の内容で管理画面を使える状態にしました。

| 項目 | 値 |
|------|----|
| チーム名 | `fragrant-river-c80b`。自動で付いた名前で、変更していません |
| チームドメイン | `https://fragrant-river-c80b.cloudflareaccess.com` |
| アプリケーション名 | `holter-analysis-assist-license-console` |
| 宛先 | `holter-analysis-assist-license-server.umn-holter.workers.dev/console` と `.../console/*` |
| ポリシー | `license-console-operators`。許可。メール `ttakahashi@umn.co.jp` |
| セッション期間 | 24 時間 |
| AUD タグ | `9368a7bc37089d8a6c73d8455e9ad794889f5f3b73b8541628922d370e980a4b` |
| ログイン方法 | Cloudflare の ID プロバイダー |
| 管理画面 | `https://holter-analysis-assist-license-server.umn-holter.workers.dev/console/licenses` |

アプリケーションの多要素認証は、作成時点では要求していません。Access の画面に「アカウントで多要素認証が有効になっていません」と出ており、先に要求すると運営者がサインインできなくなるためです。有効にするときは、先に **Access コントロール** → **Access 設定** → **多要素認証(MFA)を許可する** で認証手段を許可し、運営者が登録したあとで、アプリケーションの MFA を要求します。Cloudflare アカウントで入る場合は、そのアカウントの二要素認証も有効にします。

運営者を追加するときは、ポリシー `license-console-operators` のメール条件にアドレスを足して保存します。

`CONSOLE_SESSION_SECRET` を変えると、全運営者のセッションが切れ、再度サインインが必要になります。

## 11. 更新と切り戻し

コードを更新して再デプロイするときは、次の順です。

1. 変更を取り込む。
2. `uv sync` と `npm ci` を実行する。
3. `uv run pytest` でテストする。
4. 新しいマイグレーションがあれば `uv run pywrangler d1 migrations apply DB --remote` を実行する。
5. `uv run pywrangler deploy` を実行する。
6. `GET /healthz` で起動を確認する。

問題が出たときは、Cloudflare ダッシュボードの Worker から前のバージョンへ戻せます。管理画面だけを止める場合は、Access アプリケーションを無効にします。追加した D1 の列とテーブルは、残しても API の動作には影響しません。

D1 の内容を戻す操作は、Free プランでは直近 7 日分の時点復元が使えます。復元の前に、対象の時刻と影響範囲を確認してください。

## 設定値の対応

| 設定 | 置き場所 | 納品後に変えるもの |
|------|----------|-------------------|
| `database_id` | `wrangler.jsonc` | デプロイ先アカウントで作った D1 の ID |
| `workers_dev` | `wrangler.jsonc` | `workers.dev` で公開するなら `true`。独自ドメインなら `false` |
| `routes` | `wrangler.jsonc` | 独自ドメインを使うときだけ追加 |
| `ACCESS_TEAM_DOMAIN` | `wrangler.jsonc` の `vars` | `https://fragrant-river-c80b.cloudflareaccess.com`。空の間、管理画面は 503 |
| `ACCESS_AUD` | `wrangler.jsonc` の `vars` | `9368a7bc37089d8a6c73d8455e9ad794889f5f3b73b8541628922d370e980a4b` |
| `ADMIN_API_TOKEN` | Worker Secret | デプロイ先で新しく生成した値 |
| `CONSOLE_SESSION_SECRET` | Worker Secret | デプロイ先で新しく生成した値 |
| `ratelimits.namespace_id` | `wrangler.jsonc` | アカウント内で重複するときだけ変更 |

## うまくいかないとき

| 症状 | 確認すること |
|------|----------------|
| デプロイが workers.dev の登録を求める | アカウントの workers.dev サブドメインを登録してから、もう一度デプロイする |
| デプロイ直後の HTTPS が失敗する | 証明書の準備中のことがある。数分待ってから再度開く |
| D1 のエラーでデプロイまたは実行が失敗する | `database_id` が、いまログインしているアカウントのデータベースを指しているか |
| 管理 API が常に 401 | `ADMIN_API_TOKEN` が登録されているか。送っている値が一致しているか |
| `/console` が 503 | `CONSOLE_SESSION_SECRET`、`ACCESS_TEAM_DOMAIN`、`ACCESS_AUD` が揃っているか。片方だけだと 503 のまま |
| Access のログイン後も画面に入れない | Worker 側の `ACCESS_AUD` が、そのアプリケーションの AUD タグと一致しているか |
| クライアントの呼び出しが Access のログインへ送られる | Access アプリケーションの対象に `/v1` が含まれていないか |
