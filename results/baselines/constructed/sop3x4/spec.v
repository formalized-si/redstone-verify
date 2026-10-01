module sop3x4(input a0, input a1, input a2, input b0_0, input b0_1, input b0_2, input b1_0, input b1_1, input b1_2, input b2_0, input b2_1, input b2_2, output y);
  assign y = (a0 & a1 & a2) | (b0_0 & b0_1 & b0_2) | (b1_0 & b1_1 & b1_2) | (b2_0 & b2_1 & b2_2);
endmodule
