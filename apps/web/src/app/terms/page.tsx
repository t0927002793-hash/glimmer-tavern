import type { Metadata } from "next";
import Link from "next/link";
import { LegalPage, Section } from "@/components/legal-page";
import { getMerchant, getPassDailyLimit } from "@/lib/site";

export const metadata: Metadata = { title: "服務條款" };

export default function TermsPage() {
  const merchant = getMerchant();
  return (
    <LegalPage
      title="服務條款"
      intro="使用微光酒館（以下稱「本服務」）前，請先閱讀以下條款。開始使用或完成付款，即表示您同意遵守。"
    >
      <Section title="一、服務內容">
        <p>
          本服務由 {merchant.name} 營運，提供「AI
          情感對話策略分析與數位內容服務」。您上傳聊天截圖後，系統以人工智慧產生文字分析報告、回覆建議與語音內容。
        </p>
        <ul>
          <li>AI 情感對話策略分析報告：NT$199／單次，包含一次完整分析報告與語音錦囊。</li>
          <li>
            微光靈犀伴侶 7 日數位陪伴通行證：NT$599／7 日，自通行碼核發起 168 小時內有效，每日使用上限為{" "}
            {getPassDailyLimit()} 次，不會自動續扣。
          </li>
        </ul>
      </Section>
      <Section title="二、分析結果的性質與免責">
        <p>
          分析內容由 AI
          依您提供的截圖推論產生，可能有誤或不完整，僅供溝通參考，不代表對方的真實想法，也不保證任何關係發展或結果。是否採用建議，由您自行判斷並負責。
        </p>
        <p>
          本服務並非醫療、心理諮商或法律服務，內容不構成醫療、心理諮商或法律意見。如有相關需求，請洽合格專業人員。若您或他人有立即危險，請撥打
          110 或 119；情緒困擾可撥打衛生福利部 1925 安心專線，遭遇家庭暴力或性侵害可撥打 113 保護專線。
        </p>
      </Section>
      <Section title="三、使用資格">
        <p>您須年滿 18 歲並具完全行為能力；未成年人應取得法定代理人同意後使用。</p>
      </Section>
      <Section title="四、合理使用規範">
        <p>您同意不得：</p>
        <ul>
          <li>上傳您無權使用的內容，或未適當遮蔽他人姓名、電話、帳號等可識別資訊。</li>
          <li>將分析結果用於騷擾、跟蹤、威脅、詐騙或其他侵害他人權益的行為。</li>
          <li>上傳違法、性露骨或涉及未成年人之不當內容。</li>
          <li>以自動化程式大量存取、規避使用限制、轉售服務，或公開分享通行碼。</li>
          <li>提交偽造、變造或重複使用的付款證明。</li>
        </ul>
        <p>違反上述規範時，我們得暫停或終止服務，並依法處理。</p>
      </Section>
      <Section title="五、付款與交付">
        <p>
          價格均為新台幣含稅價，以結帳頁顯示為準。付款確認後，內容立即於網頁解鎖交付。請保留訂單編號並使用同一瀏覽器查看報告。單次分析報告與 7 日通行證的退款條件不同，詳見
          <Link href="/refund">《數位商品退款政策》</Link>。
        </p>
      </Section>
      <Section title="六、智慧財產權">
        <p>
          您上傳內容的權利仍屬原權利人。您可在個人範圍內使用取得的報告、回覆建議與語音；未經同意，不得以營利目的重製或散布。
        </p>
      </Section>
      <Section title="七、服務變更與責任範圍">
        <p>
          我們會盡合理努力維持服務穩定。如因可歸責於我們的事由未能交付，將依退款政策處理。本條款不排除或限制依法不得排除的消費者權利。
        </p>
      </Section>
      <Section title="八、準據法與管轄">
        <p>
          本條款以中華民國法律為準據法。因本服務所生爭議，雙方同意以臺灣臺北地方法院為第一審管轄法院，但不影響消費者保護法第
          47 條及民事訴訟法有關小額訴訟管轄之適用。
        </p>
      </Section>
    </LegalPage>
  );
}
