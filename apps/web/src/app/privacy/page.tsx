import type { Metadata } from "next";
import Link from "next/link";
import { LegalPage, Section } from "@/components/legal-page";

export const metadata: Metadata = { title: "隱私權政策" };

export default function PrivacyPage() {
  return (
    <LegalPage
      title="隱私權政策"
      intro="您交給我們的是很私人的對話。我們只在完成服務所需的範圍內處理資料，不販售個人資料。"
    >
      <Section title="一、我們蒐集的資料">
        <ul>
          <li>聊天截圖，以及您選填的雙方關係與問題。</li>
          <li>AI 產生的分析報告、回覆建議與語音檔。</li>
          <li>訂單編號、方案、金額、付款狀態、同意條款的時間；選擇轉帳時，另包含您上傳的轉帳結果截圖。</li>
          <li>若您透過 LINE 開啟並登入，另包含經 LINE 驗證的使用者識別碼。</li>
          <li>為防止濫用而短暫處理的 IP 位址。</li>
        </ul>
        <p>我們不會取得您的完整信用卡號。上傳前，建議先遮蔽截圖中的姓名、電話與帳號。</p>
      </Section>
      <Section title="二、使用目的">
        <p>用於產生分析、交付內容、確認付款、處理客服與退款、防止詐欺與濫用，以及履行法定義務。</p>
      </Section>
      <Section title="三、保存期間">
        <ul>
          <li>聊天截圖原圖：僅供當次分析，不寫入資料庫，並於 24 小時內自動清除。</li>
          <li>分析報告與語音檔：為讓您再次查看而保存，您可隨時來信要求刪除。</li>
          <li>轉帳結果截圖：審核結案後，自上傳日起保存 30 天供帳務查核，期滿刪除。</li>
          <li>訂單與帳務紀錄：依稅務及商業會計相關法令保存。</li>
        </ul>
      </Section>
      <Section title="四、第三方服務">
        <p>為完成服務，必要資料會傳送給以下服務商處理：</p>
        <ul>
          <li>
            OpenAI：接收聊天截圖與轉帳結果截圖進行辨識分析，並將腳本轉為語音。資料會傳輸至境外，OpenAI
            可能依其政策為安全監控目的保留資料最長約 30 日。
          </li>
          <li>藍新金流：處理線上付款。您的付款資料直接提供給該公司，並適用其隱私權政策。</li>
          <li>LINE：當您從 LINE 開啟本服務時，用於驗證身分。</li>
          <li>雲端主機與資料庫服務商：儲存服務運作所需資料。</li>
        </ul>
        <p>除上述情形、取得您的同意或依法律要求外，我們不會將個人資料提供給其他第三方。</p>
      </Section>
      <Section title="五、瀏覽器儲存">
        <p>
          我們會在您的瀏覽器儲存訂單存取憑證，讓您回來查看報告。清除瀏覽資料後，憑證也會消失，請保留訂單編號以便聯絡客服。本站不使用廣告追蹤
          Cookie。
        </p>
      </Section>
      <Section title="六、您的權利">
        <p>
          依個人資料保護法，您可請求查詢、閱覽、製給複本、補充或更正、停止蒐集處理利用，以及刪除個人資料。請附上訂單編號，透過
          <Link href="/contact">聯絡我們</Link>頁面提供的方式提出。若您不提供截圖，我們將無法進行分析。
        </p>
      </Section>
      <Section title="七、資料安全與政策更新">
        <p>
          我們採用加密傳輸、存取權杖與權限控管保護資料。政策如有重大變更，會於本頁公告並更新生效日期。
        </p>
      </Section>
    </LegalPage>
  );
}
