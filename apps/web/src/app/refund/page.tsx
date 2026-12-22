import type { Metadata } from "next";
import Link from "next/link";
import { LegalPage, Section } from "@/components/legal-page";

export const metadata: Metadata = { title: "數位商品退款政策" };

export default function RefundPage() {
  return (
    <LegalPage
      title="數位商品退款政策"
      intro="本站商品為線上即時交付的數位內容，購買前請先查看免費初步診斷，確認符合需求後再付款。"
    >
      <Section title="一、單次分析報告（NT$199）">
        <p>依消費者保護法第 19 條第 1 項但書，以及《通訊交易解除權合理例外情事適用準則》第 2 條第 5 款：</p>
        <blockquote className="my-4 border-l-2 border-amber bg-white/[0.03] px-5 py-4">
          非以有形媒介提供之數位內容或一經提供即為完成之線上服務，經消費者事先同意始提供。
        </blockquote>
        <p>
          「AI 情感對話策略分析報告」（NT$199／單次）及其語音錦囊屬於上述類型。結帳前，您須主動勾選同意本政策；付款確認並開始提供內容後，不適用
          7 日無條件解除契約（退貨）之規定。
        </p>
      </Section>
      <Section title="二、7 日數位陪伴通行證（NT$599）">
        <p>
          「微光靈犀伴侶 7 日數位陪伴通行證」是連續 7 日（168
          小時）的數位陪伴服務，退費方式如下：
        </p>
        <ul>
          <li>通行碼未啟用前 7 日內可申請全額退費。</li>
          <li>啟用後依未到期天數比例計算退費。</li>
        </ul>
        <p>
          通行碼自付款確認、核發時起算 7 日（168 小時）有效。比例退費以這段有效期間為基準，按申請退費時尚未到期的時間比例計算應退金額，計算至新台幣元為止。
        </p>
      </Section>
      <Section title="三、其他可申請全額退款的情形">
        <ul>
          <li>付款成功，但因系統故障未交付報告、語音錦囊或通行碼，且我們無法補正。</li>
          <li>同一筆訂單重複扣款或重複轉帳，重複部分全額退還。</li>
          <li>實際扣款金額高於結帳頁顯示金額，差額全額退還。</li>
        </ul>
      </Section>
      <Section title="四、退款流程">
        <ol>
          <li>
            請透過<Link href="/contact">聯絡我們</Link>頁面的客服信箱或電話提出，並提供訂單編號、付款時間與付款證明。
          </li>
          <li>我們確認符合退款情形後，於收到完整資料起 3 個工作天內完成退款作業。</li>
          <li>信用卡付款原則上退回原卡；轉帳付款退回您指定的本人帳戶。實際入帳時間依銀行或發卡機構作業而定。</li>
        </ol>
      </Section>
      <Section title="五、其他說明">
        <p>
          AI
          分析為參考性內容，僅因個人主觀感受與預期不同，不屬於未交付或系統故障。若報告出現亂碼、內容缺漏或明顯與截圖無關，請聯絡客服，我們會協助補正。
        </p>
        <p>本政策不影響您依法享有的其他權利。</p>
      </Section>
    </LegalPage>
  );
}
