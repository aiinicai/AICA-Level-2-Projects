package com.example

import com.example.tds.IndianCurrencyFormatter
import com.example.tds.SimpleDate
import com.example.tds.TdsCalculatorEngine
import com.example.tds.TdsCatalog
import java.math.BigDecimal
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class TdsCalculatorEngineTest {

  private val sampleDate = SimpleDate(2026, 12, 8)

  private fun ruleById(id: String) = TdsCatalog.rules.first { it.id == id }

  @Test
  fun `catalog contains all 10 exact TDS rules`() {
    assertEquals(10, TdsCatalog.rules.size)
  }

  @Test
  fun `contract individual HUF threshold and rate`() {
    val rule = ruleById("contract_individual_huf")
    assertEquals("Section 393(1), Table, Sl. No. 6(i)", rule.section.legalReference)

    // At 30,000 exact -> not crossed
    val atLimit = TdsCalculatorEngine.calculate(rule, BigDecimal("30000"), BigDecimal.ZERO, sampleDate)
    assertFalse(atLimit.isThresholdCrossed)
    assertEquals(BigDecimal.ZERO, atLimit.tdsAmount)
    assertEquals(BigDecimal("30000"), atLimit.netPayableAmount)

    // Above 30,000 -> 1% on full amount
    val aboveLimit = TdsCalculatorEngine.calculate(rule, BigDecimal("50000"), BigDecimal.ZERO, sampleDate)
    assertTrue(aboveLimit.isThresholdCrossed)
    assertEquals(0, BigDecimal("500").compareTo(aboveLimit.tdsAmount))
    assertEquals(0, BigDecimal("49500").compareTo(aboveLimit.netPayableAmount))

    // Single payment <= 30,000 but annual aggregate > 1,00,000
    val aggCrossed =
      TdsCalculatorEngine.calculate(rule, BigDecimal("25000"), BigDecimal("85000"), sampleDate)
    assertTrue(aggCrossed.isThresholdCrossed)
    assertEquals(0, BigDecimal("250").compareTo(aggCrossed.tdsAmount))
  }

  @Test
  fun `contract others company firm rate 2 percent`() {
    val rule = ruleById("contract_others")
    val res = TdsCalculatorEngine.calculate(rule, BigDecimal("40000"), BigDecimal.ZERO, sampleDate)
    assertTrue(res.isThresholdCrossed)
    assertEquals(0, BigDecimal("800").compareTo(res.tdsAmount))
    assertEquals(0, BigDecimal("39200").compareTo(res.netPayableAmount))
  }

  @Test
  fun `commission brokerage everyone 2 percent above 20000`() {
    val rule = ruleById("commission_everyone")
    assertEquals("Section 393(1), Table, Sl. No. 1(ii)", rule.section.legalReference)

    val under = TdsCalculatorEngine.calculate(rule, BigDecimal("20000"), BigDecimal.ZERO, sampleDate)
    assertFalse(under.isThresholdCrossed)
    assertEquals(BigDecimal.ZERO, under.tdsAmount)

    val over = TdsCalculatorEngine.calculate(rule, BigDecimal("30000"), BigDecimal.ZERO, sampleDate)
    assertTrue(over.isThresholdCrossed)
    assertEquals(0, BigDecimal("600").compareTo(over.tdsAmount))
    assertEquals(0, BigDecimal("29400").compareTo(over.netPayableAmount))
  }

  @Test
  fun `rent plant machinery 2 percent and land building 10 percent monthly 50000`() {
    val plantRule = ruleById("rent_plant_machinery")
    val landRule = ruleById("rent_land_building")
    assertEquals("Section 393(1), Table, Sl. No. 2(ii)", plantRule.section.legalReference)

    val atLimit = TdsCalculatorEngine.calculate(landRule, BigDecimal("50000"), BigDecimal.ZERO, sampleDate)
    assertFalse(atLimit.isThresholdCrossed)

    val plantOver = TdsCalculatorEngine.calculate(plantRule, BigDecimal("60000"), BigDecimal.ZERO, sampleDate)
    assertTrue(plantOver.isThresholdCrossed)
    assertEquals(0, BigDecimal("1200").compareTo(plantOver.tdsAmount))

    val landOver = TdsCalculatorEngine.calculate(landRule, BigDecimal("60000"), BigDecimal.ZERO, sampleDate)
    assertTrue(landOver.isThresholdCrossed)
    assertEquals(0, BigDecimal("6000").compareTo(landOver.tdsAmount))
    assertEquals(0, BigDecimal("54000").compareTo(landOver.netPayableAmount))
  }

  @Test
  fun `professional and technical services rates and 50000 threshold`() {
    val techRule = ruleById("prof_technical")
    val profRule = ruleById("prof_professional")
    assertEquals("Section 393(1), Table, Sl. No. 6(iii)", techRule.section.legalReference)

    val techOver = TdsCalculatorEngine.calculate(techRule, BigDecimal("100000"), BigDecimal.ZERO, sampleDate)
    assertEquals(0, BigDecimal("2000").compareTo(techOver.tdsAmount))

    val profOver = TdsCalculatorEngine.calculate(profRule, BigDecimal("100000"), BigDecimal.ZERO, sampleDate)
    assertEquals(0, BigDecimal("10000").compareTo(profOver.tdsAmount))
  }

  @Test
  fun `cash withdrawal excess only calculation for non coop and coop`() {
    val nonCoop = ruleById("cash_other_than_coop")
    val coop = ruleById("cash_coop_society")
    assertEquals("Section 393(3), Table, Sl. No. 5", nonCoop.section.legalReference)

    // 1 Cr exact -> no TDS
    val at1Cr = TdsCalculatorEngine.calculate(nonCoop, BigDecimal("10000000"), BigDecimal.ZERO, sampleDate)
    assertFalse(at1Cr.isThresholdCrossed)
    assertEquals(BigDecimal.ZERO, at1Cr.tdsAmount)

    // 1.25 Cr -> 2% on excess 25 Lakhs = 50,000
    val over1Cr = TdsCalculatorEngine.calculate(nonCoop, BigDecimal("12500000"), BigDecimal.ZERO, sampleDate)
    assertTrue(over1Cr.isThresholdCrossed)
    assertEquals(0, BigDecimal("2500000").compareTo(over1Cr.taxableAmount))
    assertEquals(0, BigDecimal("50000").compareTo(over1Cr.tdsAmount))
    assertEquals(0, BigDecimal("12450000").compareTo(over1Cr.netPayableAmount))

    // Co-op 3.5 Cr -> 2% on excess 50 Lakhs = 1,00,000
    val over3Cr = TdsCalculatorEngine.calculate(coop, BigDecimal("35000000"), BigDecimal.ZERO, sampleDate)
    assertTrue(over3Cr.isThresholdCrossed)
    assertEquals(0, BigDecimal("5000000").compareTo(over3Cr.taxableAmount))
    assertEquals(0, BigDecimal("100000").compareTo(over3Cr.tdsAmount))
  }

  @Test
  fun `purchase of goods 0_1 percent on excess above 50 lakhs`() {
    val goodsRule = ruleById("purchase_of_goods")
    assertEquals("Section 393(1), Table, Sl. No. 8(ii)", goodsRule.section.legalReference)

    val at50L = TdsCalculatorEngine.calculate(goodsRule, BigDecimal("5000000"), BigDecimal.ZERO, sampleDate)
    assertFalse(at50L.isThresholdCrossed)

    // 65 Lakhs -> excess 15 Lakhs * 0.1% = 1,500
    val at65L = TdsCalculatorEngine.calculate(goodsRule, BigDecimal("6500000"), BigDecimal.ZERO, sampleDate)
    assertTrue(at65L.isThresholdCrossed)
    assertEquals(0, BigDecimal("1500000").compareTo(at65L.taxableAmount))
    assertEquals(0, BigDecimal("1500").compareTo(at65L.tdsAmount))
    assertEquals(0, BigDecimal("6498500").compareTo(at65L.netPayableAmount))

    // Prior 60L + current 10L -> entire 10L is excess * 0.1% = 1,000
    val withPrior =
      TdsCalculatorEngine.calculate(goodsRule, BigDecimal("1000000"), BigDecimal("6000000"), sampleDate)
    assertTrue(withPrior.isThresholdCrossed)
    assertEquals(0, BigDecimal("1000000").compareTo(withPrior.taxableAmount))
    assertEquals(0, BigDecimal("1000").compareTo(withPrior.tdsAmount))
  }

  @Test
  fun `due date rules for april to february and march`() {
    // April -> 7 May
    assertEquals(SimpleDate(2026, 5, 7), TdsCalculatorEngine.calculateDueDate(SimpleDate(2026, 4, 15)).dueDate)
    // December -> 7 Jan next year
    assertEquals(SimpleDate(2027, 1, 7), TdsCalculatorEngine.calculateDueDate(SimpleDate(2026, 12, 8)).dueDate)
    // Jan -> 7 Feb
    assertEquals(SimpleDate(2027, 2, 7), TdsCalculatorEngine.calculateDueDate(SimpleDate(2027, 1, 20)).dueDate)
    // Feb -> 7 Mar
    assertEquals(SimpleDate(2027, 3, 7), TdsCalculatorEngine.calculateDueDate(SimpleDate(2027, 2, 28)).dueDate)
    // March -> 30 April
    assertEquals(SimpleDate(2027, 4, 30), TdsCalculatorEngine.calculateDueDate(SimpleDate(2027, 3, 31)).dueDate)
  }

  @Test
  fun `indian currency formatting groups lakhs and crores`() {
    assertEquals("₹1,00,000", IndianCurrencyFormatter.formatCurrency(BigDecimal("100000")))
    assertEquals("₹50,00,000", IndianCurrencyFormatter.formatCurrency(BigDecimal("5000000")))
    assertEquals("₹1,00,00,000", IndianCurrencyFormatter.formatCurrency(BigDecimal("10000000")))
    assertEquals("₹1,234.50", IndianCurrencyFormatter.formatCurrency(BigDecimal("1234.5")))
  }
}
