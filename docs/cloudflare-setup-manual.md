# Cloudflare 設定マニュアル（画像付き）

このマニュアルは、ライセンスサーバーを Cloudflare に載せたあと、ダッシュボードで状態を確認し、管理画面用の Zero Trust（Access）を設定する手順です。画面は 2026 年 12 月時点の日本語ダッシュボードです。表示名は更新で変わることがあります。

ブラウザで開く版は [cloudflare-setup-manual.html](cloudflare-setup-manual.html) です。コマンド中心の手順は [cloudflare-setup.md](cloudflare-setup.md) にあります。

スクリーンショットのアカウント名、Account ID、支払い情報、運営者のメールアドレスは隠しています。Secret の値、API トークン、ライセンスキーは載せません。

現在の公開先は次のとおりです。

```text
https://holter-analysis-assist-license-server.umn-holter.workers.dev
```

## 1. ダッシュボードに入る

1. [Cloudflare ダッシュボード](https://dash.cloudflare.com/) にログインします。
2. アカウントホームで、対象のアカウントが選ばれていることを確認します。
3. 左メニューから **Workers & Pages**、**D1 SQLite データベース**、**Zero Trust** に進めます。

![アカウントホーム。左メニューから Workers、D1、Zero Trust に進む](images/cloudflare-setup/01-account-home.png)

## 2. Worker の公開状態を確認する

1. **コンピュート** → **Workers & Pages** を開きます。
2. `holter-analysis-assist-license-server` があることを確認します。
3. 右側の **サブドメイン** が `umn-holter.workers.dev` であることを確認します。
4. 同じ画面の **Zero Trust を設定** は、管理画面の保護を始める入口の一つです。Worker 全体を保護する操作には進みません。

![Workers & Pages の一覧。Worker 名と workers.dev の URL を確認する](images/cloudflare-setup/02-workers-list.png)

Worker 名を開くと概要が出ます。上部に公開 URL があり、バインディングに D1 の `DB` と Rate limiter の `RATE_LIMITER` があります。

![Worker の概要。公開 URL、D1、Rate limiter を確認する](images/cloudflare-setup/03-worker-overview.png)

**ドメイン** タブでは、本番の `workers.dev` が有効で、プレビュー URL が無効になっていることを確認します。カスタムドメインは、独自ドメインで公開するときだけ追加します。

![ドメインタブ。本番の workers.dev は有効、プレビューは無効](images/cloudflare-setup/04-worker-domains.png)

## 3. D1 を確認する

1. **ストレージとデータベース** → **D1 SQLite データベース** を開きます。
2. `holter-analysis-assist-license` があることを確認します。
3. 表示されている ID が、`wrangler.jsonc` の `database_id` と同じであることを確認します。別アカウントへ移す場合は、そのアカウントで作り直した ID に置き換えます。

![D1 データベース一覧](images/cloudflare-setup/05-d1-list.png)

データベース名を開くと、リージョンはアジア太平洋、テーブル数はマイグレーション適用後の状態です。ID は概要に表示されます。

![D1 の概要。リージョンとデータベース ID を確認する](images/cloudflare-setup/06-d1-detail.png)

**設定** ではリージョンを確認できます。**データベースを削除する** は押しません。

![D1 の設定。削除操作は使わない](images/cloudflare-setup/07-d1-settings.png)

## 4. 変数と Secret を確認する

Worker の **設定** を開きます。

| 種類 | 名前 | 確認すること |
|------|------|----------------|
| 変数 | `ACCESS_AUD` | Access アプリケーションの AUD タグ。設定後は値が入る |
| 変数 | `ACCESS_TEAM_DOMAIN` | `https://fragrant-river-c80b.cloudflareaccess.com`。設定後は値が入る |
| シークレット | `ADMIN_API_TOKEN` | 暗号化された値として登録済み |
| シークレット | `CONSOLE_SESSION_SECRET` | 暗号化された値として登録済み |
| バインディング | `DB` | `holter-analysis-assist-license` |
| バインディング | `RATE_LIMITER` | 名前空間 ID `1001` |

`CONSOLE_DEV_OPERATOR_EMAIL` は一覧に出しません。ローカル開発専用です。

Secret の値は画面にもコマンドの記録にも残しません。登録し直す場合は、リポジトリのルートで次を実行します。

```sh
uv run pywrangler secret put ADMIN_API_TOKEN
uv run pywrangler secret put CONSOLE_SESSION_SECRET
```

![Worker の設定。変数、シークレット、バインディングを確認する](images/cloudflare-setup/08-worker-settings.png)

## 5. 作業マシンからデプロイする

```sh
uv sync
npm ci
uv run pywrangler login
uv run pywrangler whoami
uv run pywrangler d1 migrations apply DB --remote
uv run pywrangler deploy
```

`whoami` に、操作したいアカウント名が出ることを確認してから先へ進みます。

## 6. API と管理画面の現状を確認する

```sh
curl -fsS -A 'license-setup-check/1.0' \
  https://holter-analysis-assist-license-server.umn-holter.workers.dev/healthz
```

`{"ok":true,"data":{"status":"ok"}}` が返れば起動しています。

Access の設定が終わるまで、`/console/licenses` は「管理画面が設定されていません。」を返します。これは、Access の値が空のときに管理画面を閉じる動作です。

![Access 設定前の管理画面。設定されていません、と表示される](images/cloudflare-setup/09-console-unavailable.png)

## 7. Zero Trust の無料プランを有効にする

管理画面を使うには Zero Trust が必要です。無料プランは 50 ユーザーまでです。

1. 左メニューの **Zero Trust** を開きます。
2. **Cloudflare Zero Trust へようこそ** で **はじめる** を押します。

![Zero Trust の開始画面。はじめるを押す](images/cloudflare-setup/10-zt-overview.png)

3. **プランを選択する** で、左の **Zero Trust 無料** にある **プランを選択** を押します。Standard と Enterprise は選びません。

![プラン選択。Zero Trust 無料のプランを選択を押す](images/cloudflare-setup/11-zt-plan-select.png)

4. **Zero Trust Free を有効化** で、支払い方法、請求先住所、利用規約への同意を入力します。支払い情報はこの画面を操作する人が入力します。本日の基本料金は無料プランでは `$0/月` です。
5. **無料枠を超える使用量** の毎月課金は、超過分の請求を許可する項目です。無料枠の範囲で使う場合は、内容を確認してから選びます。
6. **Zero Trust Free を有効化** を押します。

![Zero Trust Free の有効化画面。支払い方法と請求先を入力する。支払い情報は隠している](images/cloudflare-setup/12-zt-free-checkout.png)

![同意欄と Zero Trust Free を有効化ボタン](images/cloudflare-setup/13-zt-free-checkout-confirm.png)

有効化が終わると、**購入完了** と表示されます。**Zero Trust に続行** を押して次へ進みます。

![Zero Trust Free の購入完了画面](images/cloudflare-setup/13b-zt-activation-confirmation.png)

**Zero Trust に続行** を押すと、Cloudflare One の概要が開きます。右側の **アカウント詳細** にチーム名、プラン、ユーザー権限が出ます。プランが **Zero Trust Free** であることを確認します。

![Cloudflare One の概要。アカウント詳細にチーム名と Zero Trust Free が出る](images/cloudflare-setup/18-zt-get-started.png)

7. チーム名は、この画面の **チーム名** に表示された値を使います。チームドメインは次の形です。

```text
https://<チーム名>.cloudflareaccess.com
```

チーム名は任意です。このアカウントでは自動で付いた `fragrant-river-c80b` をそのまま使います。チームドメインは `https://fragrant-river-c80b.cloudflareaccess.com` です。名前を変えた場合は、変えたあとの名前を `ACCESS_TEAM_DOMAIN` に使います。

## 8. サインイン方法と多要素認証

組織を作ると、既定のログイン方法は Cloudflare の ID プロバイダーです。運営者は Cloudflare アカウントでサインインできます。

1. **Zero Trust** → **インテグレーション** → **ID プロバイダー** を開きます。
2. 会社の Google Workspace などがある場合は、その ID プロバイダーを追加します。
3. メールのワンタイム PIN を使う場合は、ログイン方法として追加します。
4. 多要素認証は ID プロバイダー側で必須にします。Cloudflare アカウントで入る場合は、そのアカウントの二要素認証を有効にします。ワンタイム PIN だけでは多要素認証になりません。
5. Access アプリケーションでは、使うログイン方法だけを有効にします。

## 9. 管理画面用の Access アプリケーションを作る

Worker の **Access** タブにある保護は、Worker 全体に掛かります。これを使うと `/v1/*` もサインイン必須になり、クライアントアプリがライセンスを確認できなくなります。管理画面は、パス単位のセルフホストアプリケーションで保護します。

![Worker の Access タブ。ここから Worker 全体の保護は有効にしない](images/cloudflare-setup/14-worker-access.png)

1. **Zero Trust** → **Access コントロール** → **アプリケーション** を開きます。
2. **アプリケーションを追加** を押し、**セルフホストとプライベート** の **パブリック DNS** を選び、**セルフホストとプライベートで続行** を押します。

![アプリケーションの種類。セルフホストとプライベートを選ぶ](images/cloudflare-setup/19-access-app-type.png)

3. 名前は `holter-analysis-assist-license-console` にします。
4. 公開ホスト名を追加し、**カスタム入力に切り替える** を押します。`workers.dev` はゾーンの一覧に出ないためです。

![公開ホスト名のカスタム入力](images/cloudflare-setup/20-access-custom-input.png)

![2 つ目の宛先を追加し、カスタム入力に切り替える](images/cloudflare-setup/22-access-second-host.png)

5. 保護する宛先を次の 2 つにします。

```text
holter-analysis-assist-license-server.umn-holter.workers.dev/console
holter-analysis-assist-license-server.umn-holter.workers.dev/console/*
```

![1 つ目の宛先。ホスト名と /console](images/cloudflare-setup/21-access-destination.png)

`/console/*` は `/console` 配下を含み、`/console/assets/*` も対象になります。`/console` 自身は 2 つ目のパターンに含まれないため、1 つ目も入れます。入力欄では 2 つ目の値が途中までしか見えないことがあります。保存前に、欄の値全体が `/console/*` で終わっていることを確認します。

6. `/v1`、`/v1/*`、`/healthz`、ホスト名全体は宛先に入れません。
7. **新しいポリシーを作成** を押し、名前を `license-console-operators`、アクションを **許可**、含める条件を **メール** にします。運営者のメールアドレスを入れ、Enter で確定してから **ポリシーを保存** を押します。最初の許可対象は `ttakahashi@umn.co.jp` です。画面ではアドレスを隠しています。

![許可ポリシー。メール条件に運営者を入れる](images/cloudflare-setup/23-access-policy-email.png)

![保存したポリシーと 2 つの宛先](images/cloudflare-setup/24-access-policy-saved.png)

8. セッション期間は `24 hours` にします。管理画面側の無操作による失効は、これとは別に 8 時間です。プレビューに、ポリシーと 2 つの宛先が出ていることを確認します。

![セッション期間 24 hours と宛先のプレビュー](images/cloudflare-setup/25-access-session.png)

9. **MFA** タブを確認します。作成時点では、アカウントの多要素認証がまだ有効になっていないため、アプリケーションでは要求しません。先に要求すると、運営者がサインインできなくなります。

![MFA タブ。アカウント側の多要素認証が未設定のため要求しない](images/cloudflare-setup/26-access-mfa.png)

10. **作成** を押します。「アプリケーションが正常に構成されました」と出れば完了です。

![作成したアプリケーションの一覧](images/cloudflare-setup/27-access-created.png)

入力する宛先とポリシーの対応です。

![Access アプリケーションの入力項目。パスは /console と /console/* に限る](images/cloudflare-setup/17-access-app-fields.png)

## 10. AUD タグとチームドメインを Worker に設定する

1. 作成したアプリケーションを開き、**追加設定** の **アプリケーション オーディエンス (AUD) タグ** を控えます。

![追加設定に表示される AUD タグ](images/cloudflare-setup/28-access-aud.png)

2. チームドメインを確認します。このアカウントでは `https://fragrant-river-c80b.cloudflareaccess.com` です。
3. `wrangler.jsonc` の `vars` に入れます。

```jsonc
"vars": {
  "ACCESS_TEAM_DOMAIN": "https://fragrant-river-c80b.cloudflareaccess.com",
  "ACCESS_AUD": "9368a7bc37089d8a6c73d8455e9ad794889f5f3b73b8541628922d370e980a4b"
}
```

4. もう一度デプロイします。

```sh
uv run pywrangler deploy
```

ダッシュボードの変数画面でも名前は確認できます。値を画面で変えた場合も、次のデプロイで `wrangler.jsonc` の内容に戻ることがあります。本番の値は `wrangler.jsonc` に書いてからデプロイします。

アプリケーションを作り直すと AUD タグが変わります。その場合は、新しいタグに置き換えてからデプロイします。

## 11. 管理画面を確認する

管理画面の入口は次のとおりです。

```text
https://holter-analysis-assist-license-server.umn-holter.workers.dev/console/licenses
```

1. サインインしていない状態で `/console/licenses` を開きます。Access のログインへ送られれば、パスの保護が効いています。

![サインインしていないときの Access ログイン](images/cloudflare-setup/29-access-login.png)

2. **Cloudflare** を選び、許可した運営者でサインインします。一覧が開き、メニューの **サインイン中** に自分のメールアドレスが出ます。画面ではアドレスを隠しています。

![サインイン後のライセンス一覧](images/cloudflare-setup/30-console-licenses.png)

![メニューにサインイン中の運営者が出る](images/cloudflare-setup/31-console-menu.png)

3. **新しいライセンスを発行する** を開くと、発行画面が出ます。確認のためだけに新しいライセンスは作らなくて構いません。

![ライセンスの発行画面](images/cloudflare-setup/32-console-new.png)

4. 許可していないアカウントでは入れないことを確認します。
5. `/v1/licenses/verify` は Access のログインなしで使えることを確認します。ライセンスキーは `Authorization: Bearer` で送り、URL には含めません。
6. `/healthz` はこれまでどおり応答することを確認します。

運営者を追加するときは、**Access コントロール** → **ポリシー** で `license-console-operators` を開き、メール条件にアドレスを足して保存します。

多要素認証を Access で要求するときは、先に **Access コントロール** → **Access 設定** → **多要素認証(MFA)を許可する** で認証手段を許可します。運営者が登録したあとで、アプリケーションの MFA を要求します。Cloudflare アカウントで入る場合は、そのアカウントの二要素認証も有効にします。ワンタイム PIN だけでは多要素認証になりません。

## 12. 更新と切り戻し

コードを更新するときは、テスト、未適用マイグレーション、デプロイ、`/healthz` の確認の順で進めます。

問題が出たときは、Worker の **デプロイ** タブで以前のバージョンへ戻せます。一覧の操作メニューから、戻すバージョンを選びます。

![デプロイタブ。以前のバージョンへ戻すときに使う](images/cloudflare-setup/15-worker-deployments.png)

管理画面だけを止める場合は、Access アプリケーションを無効にします。

D1 を過去の時点へ戻す場合は、データベースの **タイムトラベル** を使います。Free プランでは過去 7 日以内です。復元すると、現在のデータベースの内容が置き換わります。実行前に、戻す日時と影響範囲を確認します。

![D1 のタイムトラベル。復元は内容を置き換える](images/cloudflare-setup/16-d1-time-travel.png)

## うまくいかないとき

| 症状 | 確認すること |
|------|----------------|
| デプロイ直後の HTTPS が失敗する | 新しい `workers.dev` では証明書の準備に数分かかることがある。待ってから再度開く |
| `/console` が「管理画面が設定されていません。」のまま | `ACCESS_TEAM_DOMAIN` と `ACCESS_AUD` の両方を入れ、再デプロイしたか |
| `/console` が Access のログインへ送られない | 宛先のホスト名とパスが公開 URL と一致しているか。Worker 全体の保護ではなく、パス単位のアプリケーションか |
| サインイン後も画面に入れない | `ACCESS_AUD` が、そのアプリケーションの AUD タグと一致しているか。ポリシーが運営者のメールを許可しているか |
| クライアントの呼び出しが Access のログインへ送られる | 宛先に `/v1` またはホスト名全体が入っていないか。Worker の Access タブで全体保護を有効にしていないか |
| 管理 API が常に 401 | `ADMIN_API_TOKEN` が登録されているか。送っている値が一致しているか |

## 設定値の対応

| 設定 | 置き場所 | 内容 |
|------|----------|------|
| 公開 URL | Worker のドメイン | `https://holter-analysis-assist-license-server.umn-holter.workers.dev` |
| `database_id` | `wrangler.jsonc` | このアカウントの D1 ID |
| `ACCESS_TEAM_DOMAIN` | `wrangler.jsonc` の `vars` | `https://fragrant-river-c80b.cloudflareaccess.com` |
| `ACCESS_AUD` | `wrangler.jsonc` の `vars` | `9368a7bc37089d8a6c73d8455e9ad794889f5f3b73b8541628922d370e980a4b` |
| `ADMIN_API_TOKEN` | Worker Secret | 管理 API の Bearer トークン |
| `CONSOLE_SESSION_SECRET` | Worker Secret | 管理画面セッションの署名鍵 |
| `ratelimits.namespace_id` | `wrangler.jsonc` | 初期値は `1001` |
